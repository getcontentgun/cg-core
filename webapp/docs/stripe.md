# The account at Stripe

The tenants pay through Stripe: it collects the money, writes the invoices and adds the tax. What
the webapp does for that is under [Payments](../README.md#payments). This page is about the account
behind it.

Everything here is done twice: in a sandbox first, then in the live account. A sandbox is a place to
try things out, with test data in place of money, and it has settings, keys and customers of its
own. The webapp goes by the key and keeps the two apart, so whoever has paid in a sandbox has no
payment method in the live account yet.

This guide follows Stripe's docs of December 2026. Since then a label can have got another name.

## 1. Settings

The top of the Dashboard shows whether the sandbox or the live account is open.

| Page | What to set |
|---|---|
| [Payment methods](https://dashboard.stripe.com/settings/payment_methods) | **SEPA Direct Debit** and **Cards** on, everything else off. A customer chooses from what is on here. In the live account, Stripe checks somebody's identity once more before it allows direct debits, so begin with this page |
| [Tax](https://dashboard.stripe.com/settings/tax) | The address of the company that runs ContentGun. Stripe also wants a preset tax code, and to know whether prices include tax. What is chosen there makes no difference, because the webapp says both for its own prices |
| [Tax registrations](https://dashboard.stripe.com/tax/locations) | Germany, collecting at once. Without a registration the tax on every invoice is 0, and Stripe reports no error |
| [Retries](https://dashboard.stripe.com/revenue_recovery/retries) | Under **Subscription status**, for **If all retries for a payment fail**: **Leave the subscription past-due**. Under **Local payment methods**, the retries for **SEPA Direct Debit** on. Without them Stripe tries a direct debit only once |
| [Mails about failed payments](https://dashboard.stripe.com/revenue_recovery/emails) | **Send emails when card payments fail** on, with a link to a page of Stripe, on which the customer enters another payment method |
| [Subscriptions and emails](https://dashboard.stripe.com/settings/billing/automatic) | **Send finalized invoices to customers** on |
| [Invoices](https://dashboard.stripe.com/settings/billing/invoices/general) | Numbers **sequentially across your account**, and the address of the company. Under **Invoice tax information** its VAT ID, and there **Add to defaults**, which puts it on every invoice |

## 2. The key

The keys are under [API keys](https://dashboard.stripe.com/apikeys). In a sandbox, take the secret
key that is there, which starts with `sk_test_`. In the live account, make one that may do only what
the webapp does: **Create secret key**, then **Assign permissions to your key**. Whoever may write
may read as well.

| Permission | For |
|---|---|
| `customer_write` | the customers, with their billing address and VAT ID |
| `product_write` | a product for each plan, which the invoices name |
| `checkout_session_write` | the links |
| `subscription_write` | what is charged, and until when |
| `invoice_read` | what is paid |
| `plan_write` | the price in a link and in a subscription |

They are called that in [Stripe's list](https://docs.stripe.com/keys/permissions-reference), which
does not say whether a price inside of a link needs the last one. When one is missing, `checkout`,
`plan` and `payments` show what Stripe says about it.

The key goes into the settings of the service, in production into `webapp.env`:

```
STRIPE_SECRET_KEY=
```

The publishable key is of no use here, because nothing of Stripe runs on the pages of the web app.

## 3. The address for Stripe's messages

Stripe tells the webapp when somebody has paid, when a payment has failed and when a subscription
has changed. Under [Webhooks](https://dashboard.stripe.com/webhooks), create an event destination:

1. Take the events from **Your account** and the payload format **Snapshot**. Stripe recommends the
   other one, **Thin**, but that does not say which customer a message is about. Any version of the
   API will do.
2. Choose these events:

   ```
   checkout.session.completed
   customer.subscription.updated
   customer.subscription.deleted
   invoice.paid
   invoice.payment_failed
   invoice.finalization_failed
   ```

3. Choose **Webhook endpoint** and enter the address, `PUBLIC_APP_URL` of the service with
   `/webhooks/stripe` behind it:

   ```
   https://app.contentgun.de/webhooks/stripe
   ```

4. Reveal its signing secret, which starts with `whsec_`. It goes into the same settings:

   ```
   STRIPE_WEBHOOK_SECRET=
   ```

Without the secret the webapp does not have this address. That is right for a computer at home,
which Stripe cannot reach: there, `payments` asks Stripe instead.

## 4. Try it out

In the sandbox, with a tenant of your own:

1. Give it a plan that costs something and a billing address, then make the link and open it. All
   three are on the page of the tenant, and on the console as `plan`, `billing` and `checkout`.
2. Pay with [test data of Stripe](https://docs.stripe.com/testing):

   | Test data | What happens |
   |---|---|
   | card `4242 4242 4242 4242`, any day in the future, any three digits | It is charged at once |
   | IBAN `DE89370400440532013000` | It is charged a few minutes later |
   | IBAN `DE62370400440532013001` | The payment fails, and the admins get a mail |

3. Under "Plan" of the tenant, the state follows a moment later. If it does not, Stripe's messages
   do not arrive: the event destination lists each one with what the webapp has answered.

With the key and the secret of the live account nobody has a payment method yet, the tenant of this
test included. There is nothing to clean up.

## What to expect

- **The webapp leads what was agreed.** Plan, price, end and billing address are changed there. What
  somebody changes in the Dashboard instead, the webapp does not take over. A refund, a credit note
  or a credit for the next invoice is made in the Dashboard.
- **A customer whose payment has failed gets a mail of Stripe,** with a link to enter another
  payment method. Stripe's docs name cards only for these mails. So after a direct debit that failed,
  send the customer the payment page of the open invoice, which the Dashboard has. `checkout` makes
  no second link while there is a subscription.
- **Stripe tries a direct debit again only when the account had too little money in it.** That is
  twice at most, within 30 days. After any other reason, such as a closed account, nothing happens
  until the customer pays in another way.
- **A direct debit can come back.** For eight weeks a customer can have the bank return it, without
  a reason. Stripe takes the money back and lists a dispute, and the webapp goes on saying that the
  invoice is paid.
- **A company in another country of the EU pays no tax here,** as soon as its VAT ID has the right
  format. Whether the number exists is checked by Stripe afterwards, in the register of the EU, and
  the customer's page in the Dashboard shows the result. Outside of the EU there is no tax either.
- **The account can have other customers.** The webapp knows its own and passes over the messages
  about everybody else.
- **`remove` ends the subscription and nothing else.** The customer and the invoices stay at Stripe,
  because invoices have to be kept.

## The version of the API

`VERSION` in `app/stripe.py` names the version in which Stripe answers, `2026-12-16.endive`. Stripe
keeps it working, so it changes only together with the code. Its messages come in the version that
was chosen for the event destination, which makes no difference: the webapp reads only whom they are
about, and then asks.
