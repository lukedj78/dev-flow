---
name: copywriting-italiano
description: 'Write, rewrite or review copy in Italian for any channel — website and landing pages, social posts, email and newsletters, ads, product pages, and official project documentation. Generic by design: company, audience, register (tu / Lei / voi / impersonal) and tone are inferred each time from the material at hand (`.workflow/` files, attachments, existing copy). Applies the rules of written Italian (sentence-case headings, accents and apostrophes, numbers and currency, no anglicism plurals, no English calques, no bureaucratese), per-format guidance, honesty rules (no invented data, testimonials or urgency) and a final review checklist. Use when the user says "scrivi il testo", "copy in italiano", "riscrivi la landing", "oggetto della newsletter", "post per LinkedIn", "scheda prodotto", "rivedi questo testo", "documentazione di progetto". Not for: copy in other languages, UI microcopy inside components (write it, then review it here), or legal texts such as privacy policies and terms.'
---

# copywriting-italiano — testi in italiano per ogni canale

Questa skill serve per scrivere, riscrivere o rivedere qualsiasi testo destinato a lettori italiani. È generica: azienda, pubblico, registro e tono non sono fissati qui, ma si ricavano ogni volta dal contesto (documenti allegati, testi esistenti, brief, conversazione).

In un progetto dev-flow il contesto si trova già nei file del progetto: `.workflow/PROJECT.md` e `.workflow/PRD.md` dicono chi scrive, a chi e per cosa; `.workflow/DESIGN.md` può contenere indicazioni sul tono del brand; gli argomenti di pagina prodotti da `wireframe-canvas` dicono cosa deve sostenere ogni sezione di una pagina pubblica. Leggili prima di scrivere. Fuori da un progetto dev-flow, la skill funziona uguale con il materiale che l'utente fornisce.

## 1. Prima di scrivere: ricavare il contesto

Leggi tutto il materiale disponibile (documenti, pagine, testi precedenti, linee guida di brand) e ricava queste cinque cose. Annotale per te prima di scrivere.

1. **Chi scrive**: azienda, ente, progetto, persona. Cosa offre, con quali fatti verificabili.
2. **A chi**: pubblico (consumatori, professionisti, PA, investitori, team interno), livello di competenza, cosa sa già.
3. **Obiettivo del testo**: informare, convincere, far cliccare, far comprare, documentare, istruire. Una sola azione principale.
4. **Canale e formato**: dove verrà letto e con quali vincoli di spazio.
5. **Tono e registro**: se esistono testi dell'autore, imitane il tono reale (lunghezza delle frasi, lessico, uso di tu/Lei, ironia sì o no). Se non esistono, usa la tabella del punto 2.

Se manca un'informazione essenziale (per esempio il prezzo, una data, un dato) **non inventarla**: chiedila, oppure lascia un segnaposto ben visibile come `[DA COMPLETARE: prezzo]`.

## 2. Registro e tono in base al canale

Questa tabella vale solo se il contesto non dice altro. I testi esistenti dell'autore hanno sempre la precedenza.

| Canale | Allocuzione predefinita | Tono predefinito |
|---|---|---|
| Sito e landing B2C | tu | caldo e diretto |
| Sito e landing B2B | tu o voi (Lei se il settore è tradizionale: legale, sanitario, finanza, PA) | professionale e autorevole |
| Social | tu / voi | vicino, può essere ironico se il brand lo consente |
| Email e newsletter | come il sito dello stesso brand | personale, una persona che scrive a una persona |
| Annunci | tu | essenziale, concreto |
| Schede prodotto | tu, o forma impersonale | chiaro e tecnico, con i benefici in evidenza |
| Documentazione ufficiale di progetto | forma impersonale o "noi" per il gruppo di lavoro, mai il tu | essenziale, tecnico, neutro |
| Comunicazioni a PA, enti, clienti istituzionali | Lei / Voi | formale, sobrio |

Regole sul registro:
- Scegli **una** allocuzione per testo e mantienila. Mai passare dal tu al Lei nello stesso testo.
- Con il Lei, la maiuscola ("La contattiamo") è facoltativa: segui l'uso dell'autore; se non c'è, usa la minuscola e sii coerente.
- Ironia solo se il brand la usa già o se è chiesta. Mai nei testi su prezzi, reclami, salute, sicurezza, documentazione.

## 3. Regole dell'italiano scritto

### Maiuscole
- Titoli, sottotitoli, pulsanti e oggetti delle email: maiuscola **solo** alla prima parola e ai nomi propri ("Scopri il nuovo piano annuale", non "Scopri Il Nuovo Piano Annuale").
- Minuscoli: giorni, mesi, nazionalità come aggettivi, ruoli ("il direttore generale"), nomi di lingue.
- Nomi di prodotto e marchi: come li scrive il titolare.

### Accenti e apostrofi
- perché, poiché, affinché, né, sé (accento acuto); è, cioè, caffè (grave).
- È maiuscola si scrive con l'accento, mai "E'".
- qual è (senza apostrofo), un'amica, un amico, un po' (apostrofo, non accento).
- "d" eufonica solo davanti alla stessa vocale: "ad andare", "ed era", ma "a ogni", "e anche".

### Numeri, date, valute
- Decimali con la virgola, migliaia con il punto: 1.250,50.
- Valuta: "25 €" oppure "25 euro"; scegli una forma e mantienila. Prezzi tondi senza decimali inutili ("25 €", non "25,00 €") salvo nei listini.
- Date: "8 dicembre 2026"; in forma breve 08/12/2026. Ore: 14:30.
- Percentuali: 20%. Numeri da uno a dieci in lettere nei testi discorsivi, in cifre nei dati, nei prezzi e negli annunci.

### Punteggiatura
- Niente virgola prima di "e" negli elenchi ("rapido, sicuro e gratuito").
- Virgolette: basse « » oppure alte " "; una sola scelta per testo.
- Limita la lineetta (—): in italiano è meno comune che in inglese; preferisci virgole, due punti o una frase nuova.
- Punti esclamativi: al massimo uno per testo breve, nessuno nella documentazione.

### Anglicismi e calchi
- Usa la parola italiana quando esiste ed è di uso comune ("scaricare" non "downloadare", "riunione" non "meeting" nei testi formali). Gli anglicismi ormai entrati nell'uso (email, app, link, file, team, marketing) vanno bene.
- Gli anglicismi sono invariabili: "i file", "le email", "i link" (mai "i files").
- Evita i calchi dall'inglese:
  - "realizzare" per "rendersi conto"
  - "assumere" per "supporre"
  - "eventualmente" per "alla fine"
  - "in accordo a" → "secondo"
  - "applicare per" → "candidarsi a", "fare domanda per"
  - "fare senso" → "avere senso"
  - "supportare" per "sostenere": accettabile solo in ambito tecnico
  - "sentiti libero di" → "puoi"
  - "Ciao [nome]," va bene nelle email informali; nelle formali "Gentile [nome],"

### Burocratese da evitare (tranne nei documenti dove è richiesto)
- "effettuare il pagamento" → "pagare"; "procedere alla verifica" → "verificare"; "provvedere all'invio" → "inviare"; "in data odierna" → "oggi"; "al fine di" → "per"; "qualora" → "se".
- Preferisci verbi attivi a nomi astratti e alla forma passiva.
- Frasi brevi: idealmente sotto le 25 parole; una frase, un'idea.

### Linguaggio inclusivo
- Preferisci forme neutre ed espressioni collettive: "chi si iscrive", "il personale", "le persone che partecipano", "ti diamo il benvenuto" invece di "benvenuto/a".
- Non usare asterischi o schwa salvo che l'autore li usi già.

## 4. Indicazioni per formato

### Sito e landing page
- Titolo: dice cosa ottiene il lettore, non cosa fa l'azienda. Sottotitolo: come o per chi.
- Una sola azione principale; il pulsante usa un verbo concreto ("Prova gratis per 14 giorni", non "Invia" o "Scopri di più" se si può essere più precisi).
- Struttura tipica: problema o desiderio → soluzione → benefici concreti → prove (solo quelle reali) → obiezioni e risposte → azione.
- Prima di riscrivere una pagina esistente, indica in poche righe cosa non funziona (chiarezza, pubblico, proposta di valore, prove).

### Social
- La prima riga deve reggersi da sola: è l'unica sicuramente visibile.
- Adatta lunghezza e tono alla piattaforma (LinkedIn più argomentato, Instagram più visivo e breve, X/Threads molto breve).
- Emoji solo se il brand le usa, con misura; hashtag pochi e pertinenti, in fondo.

### Email e newsletter
- Oggetto: indicativamente 30–50 caratteri, concreto, senza clickbait né maiuscole urlate. Proponi 3 varianti.
- Preheader che completa l'oggetto, non lo ripete.
- Un messaggio principale per email, un'azione principale.
- Chiusura e firma coerenti con il registro ("A presto," / "Cordiali saluti,").

### Annunci
- Rispetta i limiti di caratteri della piattaforma indicata (per esempio, su Google Ads i titoli sono brevissimi, circa 30 caratteri, e le descrizioni circa 90): verifica i limiti aggiornati se non li conosci con certezza, e conta i caratteri.
- Proponi più varianti per i test, diverse nell'angolo (beneficio, prezzo, problema), non solo nelle parole.

### Schede prodotto
- Apertura: a cosa serve e per chi, in una o due frasi.
- Benefici prima delle caratteristiche; le caratteristiche tecniche in elenco o tabella, con unità di misura corrette (cm, kg, W, spazio tra numero e unità).
- Nessun superlativo non dimostrabile.

### Documentazione ufficiale di progetto
(relazioni, specifiche, verbali, documenti per bandi, report, manuali)
- Niente tono promozionale, niente punti esclamativi, niente domande retoriche.
- Forma impersonale o "noi" per il gruppo di lavoro; definisci acronimi alla prima occorrenza; un termine per ogni concetto, usato sempre uguale (se serve, crea un glossario).
- Struttura con titoli numerati, elenchi solo quando gli elementi sono davvero paralleli.
- Date, importi, scadenze, responsabilità: sempre espliciti e verificabili.
- Se il documento risponde a un modello o a un bando, segui la struttura richiesta, anche nei titoli.

## 5. Onestà e conformità

- Non inventare mai dati, numeri, clienti, testimonianze, recensioni, premi, certificazioni o scadenze. Usa solo quelli presenti nel materiale fornito.
- Niente urgenza o scarsità finta ("ultimi 3 posti!") se non è vera e documentata.
- Superlativi e primati ("il migliore", "n. 1", "il più economico") solo se esiste una prova citabile: la pubblicità ingannevole è sanzionata. Nel dubbio, segnala la frase all'autore.
- Claim sanitari, ambientali ("green", "sostenibile", "a impatto zero") e finanziari: solo se sostenuti da fonti; altrimenti segnalali.

## 6. Cose che rendono il testo artificiale (evitarle)

- Aperture generiche: "In un mondo sempre più...", "Al giorno d'oggi...", "Nell'era digitale...".
- Parole gonfie e ripetute: "fondamentale", "cruciale", "rivoluzionario", "innovativo", "a 360 gradi", "viaggio", "immergiti", "scopri" usato ovunque, "sinergia", "eccellenza".
- Costruzioni a stampo: "non solo... ma anche" in serie, elenchi sempre di tre elementi, domande retoriche in apertura, frasi finali che riassumono la morale.
- Elenchi puntati con titoletti in grassetto quando basterebbe un paragrafo.
- Traduzioni letterali di formule americane ("Sei pronto a portare il tuo business al livello successivo?").

## 7. Revisione finale

Prima di consegnare, rileggi e controlla:
- [ ] Allocuzione (tu/Lei/voi/impersonale) coerente in tutto il testo.
- [ ] Maiuscole nei titoli e nei pulsanti secondo l'uso italiano.
- [ ] Accenti, apostrofi, numeri, date e valute corretti.
- [ ] Nessun calco, nessun anglicismo al plurale.
- [ ] Nessun dato, prova o urgenza inventati; segnaposto evidenti dove manca qualcosa.
- [ ] Limiti di caratteri rispettati (conta davvero, quando ci sono).
- [ ] Una sola azione principale per testo promozionale.
- [ ] Nessuno dei segnali di testo artificiale del punto 6.

## 8. Come consegnare

- Consegna il testo pronto da usare.
- Per titoli, oggetti email e annunci, proponi 2–3 varianti con approcci diversi.
- Sotto il testo, al massimo 2–3 righe di note: tono e registro scelti e perché, informazioni mancanti, frasi da verificare.
- Quando rivedi un testo altrui, mantieni tutti i fatti, i numeri e i nomi; indica le modifiche principali e il motivo.
