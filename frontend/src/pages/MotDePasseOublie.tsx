/**
 * « Mot de passe oublié » (pages publiques, même carte que le changement de mot de passe).
 * - /mot-de-passe-oublie : l'agent saisit son adresse. Le serveur envoie un lien par e-mail si un
 *   serveur d'e-mails est configuré, sinon transmet la demande aux administrateurs (mot de passe
 *   provisoire). Le message affiché ne dit pas si l'adresse correspond à un compte.
 * - /reinitialiser-mot-de-passe/:uid/:jeton : nouveau mot de passe choisi depuis le lien reçu.
 */
import { useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import logo from "../assets/logo-drs-sfd.png";
import { api } from "../api/client";
import { ChampMotDePasse } from "../components/ChampMotDePasse";
import { notifier } from "../lib/notifier";

const champ: CSSProperties = { height: 48, borderRadius: 10, border: "1.5px solid #D6D3D1", background: "#FFFFFF", padding: "0 16px", font: "inherit", fontSize: "var(--t-base)", color: "#0B1424" };
const libelle: CSSProperties = { fontSize: "var(--t-sm)", fontWeight: 600, color: "#1A2333" };
const bouton = (envoi: boolean): CSSProperties => ({ height: 50, border: "none", borderRadius: 10, background: "#C9A44C", color: "#0B1424", font: "inherit", fontSize: "var(--t-base)", fontWeight: 700, cursor: envoi ? "progress" : "pointer" });
/** Message d'erreur sans le nom technique du champ (« jeton : … »). */
const sansChamp = (m: string) => m.replace(/(^|— )(email|uid|jeton|nouveau_mot_de_passe|confirmation) : /g, "$1");

function Carte({ titre, intro, children }: { titre: string; intro: ReactNode; children: ReactNode }) {
  return (
    <div style={{ minHeight: "100dvh", display: "flex", alignItems: "center", justifyContent: "center", padding: "32px 16px", boxSizing: "border-box", background: "radial-gradient(900px 600px at 70% 60%, #15253F 0%, #0B1424 70%)", colorScheme: "only light" }}>
      <main style={{ width: "100%", maxWidth: 440, background: "#FFFFFF", color: "#0B1424", borderRadius: 16, padding: "32px 28px", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 22, boxShadow: "0 24px 60px rgba(0,0,0,.35)" }}>
        <img src={logo} alt="Direction de la Réglementation et de la Supervision des SFD" style={{ width: 190, height: "auto", display: "block" }} />
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <h1 style={{ margin: 0, fontSize: "var(--t-2xl)", fontWeight: 700, letterSpacing: "-0.02em" }}>{titre}</h1>
          <p style={{ margin: 0, fontSize: "var(--t-md)", color: "#4A5568", lineHeight: 1.55 }}>{intro}</p>
        </div>
        {children}
        <div style={{ fontSize: "var(--t-sm)", textAlign: "center" }}>
          <Link to="/connexion" style={{ color: "#8A6A1F", fontWeight: 500 }}>Retour à la connexion</Link>
        </div>
      </main>
    </div>
  );
}

function Erreur({ children }: { children: string | null }) {
  return children ? <div role="alert" style={{ fontSize: "var(--t-sm)", fontWeight: 500, color: "#B91C1C", lineHeight: 1.5 }}>{children}</div> : null;
}

export function MotDePasseOublie() {
  const [params] = useSearchParams();
  const [email, setEmail] = useState(params.get("email") ?? "");
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [reponse, setReponse] = useState<{ mode: "email" | "administrateur"; detail: string } | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try {
      setReponse(await api.post<{ mode: "email" | "administrateur"; detail: string }>("/auth/mot-de-passe-oublie/", { email: email.trim() }));
    } catch (err) {
      setErreur(sansChamp((err as Error).message));
    } finally {
      setEnvoi(false);
    }
  }

  if (reponse) {
    return (
      <Carte titre={reponse.mode === "email" ? "Vérifiez votre messagerie" : "Demande transmise"} intro={reponse.detail}>
        <div role="status" style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "12px 14px", borderRadius: 10, background: "#F5F5F4", color: "#5B4A1E", fontSize: "var(--t-sm)", lineHeight: 1.5 }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: "none", marginTop: 1 }}>
            {reponse.mode === "email" ? <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></> : <><circle cx="12" cy="8" r="4" /><path d="M4 21c1-4 4-6 8-6s7 2 8 6" /></>}
          </svg>
          <span>{reponse.mode === "email"
            ? <>Le lien est valable une heure et ne sert qu'une fois. Pensez à regarder dans les courriers indésirables.</>
            : <>Le mot de passe provisoire vous sera remis par un administrateur ; vous choisirez le vôtre à la connexion suivante.</>}</span>
        </div>
      </Carte>
    );
  }

  return (
    <Carte titre="Mot de passe oublié" intro="Saisissez l'adresse de votre compte pour récupérer l'accès.">
      <form onSubmit={onSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <label htmlFor="mdpo-email" style={libelle}>Email professionnel</label>
          <input id="mdpo-email" className="ci-input" type="email" required autoComplete="username" placeholder="prenom.nom@finances.gouv.sn" value={email} disabled={envoi} onChange={(e) => setEmail(e.target.value)} style={champ} />
        </div>
        <Erreur>{erreur}</Erreur>
        <button className="ci-btn" type="submit" disabled={envoi} aria-busy={envoi} style={bouton(envoi)}>{envoi ? "Envoi…" : "Récupérer l'accès"}</button>
      </form>
    </Carte>
  );
}

export function ReinitialiserMotDePasse() {
  const { uid = "", jeton = "" } = useParams();
  const navigate = useNavigate();
  const [nouveau, setNouveau] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [lienInvalide, setLienInvalide] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (nouveau !== confirmation) { setErreur("Les deux saisies du nouveau mot de passe ne correspondent pas."); return; }
    setEnvoi(true);
    setErreur(null);
    try {
      await api.post("/auth/reinitialiser/", { uid, jeton, nouveau_mot_de_passe: nouveau, confirmation });
      notifier.succes("Mot de passe modifié", "Connectez-vous avec votre nouveau mot de passe.");
      navigate("/connexion", { replace: true });
    } catch (err) {
      const message = (err as Error).message;
      if (/^jeton : /.test(message)) setLienInvalide(true);
      setErreur(sansChamp(message));
    } finally {
      setEnvoi(false);
    }
  }

  if (lienInvalide) {
    return (
      <Carte titre="Lien expiré" intro={erreur ?? "Ce lien n'est plus valable."}>
        <Link to="/mot-de-passe-oublie" className="ci-btn" style={{ ...bouton(false), display: "flex", alignItems: "center", justifyContent: "center", textDecoration: "none" }}>Refaire une demande</Link>
      </Carte>
    );
  }

  return (
    <Carte titre="Nouveau mot de passe" intro="Choisissez le mot de passe de votre compte. Vos sessions ouvertes sur d'autres postes seront fermées.">
      <form onSubmit={onSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <label htmlFor="mdpr-nouveau" style={libelle}>Nouveau mot de passe</label>
          <ChampMotDePasse id="mdpr-nouveau" className="ci-input" required autoComplete="new-password" value={nouveau} disabled={envoi} onChange={(e) => setNouveau(e.target.value)} style={champ} aria-describedby="mdpr-regles" />
          <span id="mdpr-regles" style={{ fontSize: "var(--t-xs)", color: "#6B7280", lineHeight: 1.5 }}>8 caractères au moins, pas uniquement des chiffres ; évitez votre nom et les mots trop courants.</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <label htmlFor="mdpr-confirmation" style={libelle}>Confirmer le nouveau mot de passe</label>
          <ChampMotDePasse id="mdpr-confirmation" className="ci-input" required autoComplete="new-password" value={confirmation} disabled={envoi} onChange={(e) => setConfirmation(e.target.value)} style={champ} />
        </div>
        <Erreur>{erreur}</Erreur>
        <button className="ci-btn" type="submit" disabled={envoi} aria-busy={envoi} style={bouton(envoi)}>{envoi ? "Enregistrement…" : "Enregistrer le mot de passe"}</button>
      </form>
    </Carte>
  );
}
