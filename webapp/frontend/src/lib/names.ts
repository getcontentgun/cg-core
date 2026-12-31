const LEGAL_FORM =
  /[\s,]+(gmbh( & co\.? kg)?|ug( \(haftungsbeschränkt\))?|ag|kg|ohg|gbr|se|e\.\s?v\.|e\.\s?k\.)$/i;
const SPELLED: Record<string, string> = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };

/** A short name for a company, for the admin to change. */
export function suggestedName(company: string): string {
  return company
    .trim()
    .replace(LEGAL_FORM, "")
    .toLowerCase()
    .replace(/[äöüß]/g, (letter) => SPELLED[letter] ?? letter)
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}
