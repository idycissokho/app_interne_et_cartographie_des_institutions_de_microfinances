/**
 * Numéros de téléphone sénégalais saisis librement (« 33 829 20 20 / 77 503 06 06 »,
 * « +221 77 195 28 29 », deux numéros collés…) : découpage, affichage et liens de contact.
 *
 * - Appel : lien tel:+221XXXXXXXXX (composé directement sur téléphone).
 * - WhatsApp : lien https://wa.me/221XXXXXXXXX (ouvre la discussion), seulement pour les
 *   portables (70, 75, 76, 77, 78) : une ligne fixe (33…) n'a pas de compte WhatsApp.
 * - Autre numéro (étranger, format inhabituel) : affiché tel quel, avec un lien d'appel
 *   construit à partir de ses chiffres (et du « + » initial) dès qu'il en compte assez.
 */

export interface Numero {
  /** « 77 195 28 29 » (ou le texte d'origine s'il n'est pas reconnu). */
  affiche: string;
  /** Lien d'appel, ou null si le numéro n'est pas reconnu. */
  appel: string | null;
  /** Lien de discussion WhatsApp (portables uniquement), sinon null. */
  whatsapp: string | null;
}

const PORTABLE = /^7[05678]/;

/** Poste (extension) en fin de numéro : « 33 829 20 20 poste 12 », « … ext. 4 », « … p. 105 ». */
const POSTE = /\s*(?:poste|ext\.?|extension|p\.)\s*\d+\s*$/i;

function neufChiffres(chiffres: string): string[] {
  if (chiffres.length === 14 && chiffres.startsWith("00221")) return [chiffres.slice(5)];
  if (chiffres.length === 12 && chiffres.startsWith("221")) return [chiffres.slice(3)];
  if (chiffres.length === 9) return [chiffres];
  // Plusieurs numéros collés sans séparateur (18, 27 chiffres…).
  if (chiffres.length % 9 === 0) return chiffres.match(/\d{9}/g) ?? [];
  return [];
}

/** Lien d'appel d'un numéro non reconnu : « + » initial (ou « 00 ») conservé, 6 à 15 chiffres. */
function appelBrut(texte: string, chiffres: string): string | null {
  if (chiffres.length < 6 || chiffres.length > 15) return null;
  const t = texte.trim();
  if (t.startsWith("+")) return `tel:+${chiffres}`;
  if (chiffres.startsWith("00") && chiffres.length > 8) return `tel:+${chiffres.slice(2)}`;
  return `tel:${chiffres}`;
}

export function numerosTelephone(texte: string | null | undefined): Numero[] {
  // Aucun chiffre (« N/A », « à compléter ») : rien à composer, le champ est traité comme vide.
  if (!texte || !/\d/.test(texte)) return [];
  const morceaux = texte.split(/[/;,|]|\bet\b|\bou\b/i).map((t) => t.trim()).filter(Boolean);
  const vus = new Set<string>();
  const resultat: Numero[] = [];
  for (const brut of morceaux) {
    const poste = brut.match(POSTE)?.[0].trim();
    const sansPoste = brut.replace(POSTE, "");
    const chiffres = sansPoste.replace(/\D/g, "");
    const reconnus = neufChiffres(chiffres);
    if (!reconnus.length) {
      if (vus.has(brut)) continue;
      vus.add(brut);
      resultat.push({ affiche: brut, appel: appelBrut(sansPoste, chiffres), whatsapp: null });
      continue;
    }
    for (const n of reconnus) {
      if (vus.has(n)) continue;
      vus.add(n);
      resultat.push({
        affiche: n.replace(/(\d{2})(\d{3})(\d{2})(\d{2})/, "$1 $2 $3 $4") + (poste && reconnus.length === 1 ? ` ${poste}` : ""),
        appel: `tel:+221${n}`,
        whatsapp: PORTABLE.test(n) ? `https://wa.me/221${n}` : null,
      });
    }
  }
  return resultat;
}
