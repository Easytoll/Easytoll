# Kompass

Kvantitativ aksjeanalyse for Oslo Børs: syklus-bevisst fundamental verdivurdering
(EPV/DDM med CAPM-diskonteringsrente) og et regelbasert, rent matematisk
momentum/mean-reversion-rammeverk med backtest, servert via en Python/FastAPI-
backend til en React-frontend.

## Arkitektur

```
kompass/
  backend/            FastAPI + EODHD-integrasjon + all finansmatematikk
    app/
      data_provider.py   EODHD-klient. Feiler eksplisitt, gjetter aldri manglende tall.
      valuation.py       CAPM, syklus-normalisert EPS, EPV, Gordon Growth/DDM (kommenterte formler)
      backtest.py        Momentum (12-1 mnd) og mean-reversion (z-score) signaler + backtest-motor
      main.py            REST-endepunkter
  frontend/           React (Vite), instrumentpanel-estetikk
    src/
      lib/valuation.js   Speiler valuation.py 1:1 for live slider-oppdatering
      components/        Sliders, steg-for-steg-visning, prishistorikk, backtest-panel
```

### Datakilde: EOD Historical Data (EODHD)

Valgt fremfor alternativene fordi:

- **Alpha Vantage**: svak/manglende dekning av Oslo Børs-tickere, og gratisnivået er
  hardt rate-limitert (5 kall/min) -- upraktisk for reell bruk.
- **Financial Modeling Prep**: solid på amerikanske aksjer, men dekningen av
  nordiske small/mid-cap-tickere (`.OL`) er upålitelig i praksis.
- **EODHD**: eksplisitt støtte for `.OL`-suffikset, historiske sluttkurser flere
  tiår tilbake, og en fundamentals-endpoint med årsregnskap flere år bakover i
  tid -- nødvendig for syklus-normalisert EPS. Se "Oppsett" under for priser.

**Viktig forbehold:** Beta hentes ikke fra leverandørens oppgitte tall (ofte
upresist/utdatert). Kompass beregner i stedet beta selv via lineær regresjon
av ukentlig aksjeavkastning mot OSEBX-indeksen (`app/valuation.py:compute_beta`),
noe som er mer presist og transparent -- formelen ligger i kildekoden, ikke
bare i UI-teksten.

## Oppsett

### 1. Skaff en EODHD API-nøkkel

1. Registrer deg på https://eodhd.com/register (Google, GitHub eller e-post).
2. Logg inn -- API-nøkkelen din ligger klar i kontrollpanelet (se etter
   "API Key" / "API Token" i kontoinnstillingene).
3. Gratisnivået gir 20 API-kall/dag med begrenset fundamentals-tilgang --
   godt nok for testing, men ikke for løpende bruk.
4. For at Kompass skal fungere fullt ut (flerårige regnskapstall for
   syklus-normalisering + 10+ års kurshistorikk) trenger du et betalt nivå.
   Bekreftede priser (hentet fra eodhd.com/pricing):
   - EOD Historical Data -- All World: $19.99/mnd (kun kurshistorikk)
   - Fundamentals Data Feed: $59.99/mnd (fundamentaldata)
   - **All-In-One Package: $99.99/mnd** -- dekker begge deler, anbefalt
     med mindre du verifiserer at Fundamentals-planen alene også inkluderer
     EOD-historikk for `.OL`-tickere.

### 2. Backend

```bash
cd kompass/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Rediger .env og lim inn EODHD_API_KEY=<din-nøkkel>

uvicorn app.main:app --reload --port 8000
```

Backend kjører nå på `http://localhost:8000`. Sjekk `http://localhost:8000/docs`
for interaktiv API-dokumentasjon.

### 3. Frontend

```bash
cd kompass/frontend
npm install

cp .env.example .env
# Standardverdien (http://localhost:8000) fungerer om du ikke har endret backend-porten

npm run dev
```

Åpne `http://localhost:5173`, skriv inn en ticker (f.eks. `EQNR.OL`, `DNB.OL`,
`MOWI.OL`) og trykk Analyser.

## Endepunkter

- `GET /analyze/{ticker}` -- fundamentaldata, CAPM-forutsetninger (med kilde:
  regresjon/historikk/standardverdi) og fullstendig verdivurdering (EPV + DDM),
  med `risk_free_rate`, `equity_risk_premium`, `beta_override`, `growth_rate`,
  `eps_mode` (`latest`/`normalized`) og `normalize_years` som justerbare query-parametre.
- `GET /historical/{ticker}?years=10` -- daglige OHLCV-kurser.
- `GET /backtest/{ticker}?strategy=momentum|mean_reversion&years=10` --
  kjører signal-strategien mot historikken og returnerer avkastningskurve,
  Sharpe, maks drawdown m.m. sammenlignet med kjøp-og-hold.

## Finansmatematikk (se `backend/app/valuation.py` for kommentert kildekode)

- **CAPM**: `r = Rf + β × ERP`
- **Syklus-normalisert EPS**: gjennomsnitt av `nettoresultat_i / aksjer_utestående_nå`
  over de siste N (standard 10) rapporterte regnskapsårene -- bruker dagens
  aksjeantall konsekvent for å nøytralisere effekten av tilbakekjøp/emisjoner.
- **Earnings Power Value**: `EPV = EPS_brukt / r`
- **Gordon Growth / DDM**: `V0 = D0 × (1 + g) / (r - g)`, krever `r > g`

Feilhåndtering: mangler et selskap utbytte, flerårige regnskapstall, eller
kan beta ikke beregnes pålitelig, vises dette eksplisitt i UI (advarsel eller
"N/A" med begrunnelse) -- appen gjetter aldri et tall den ikke har.

## Kjente begrensninger

- Gratisnivået hos EODHD er begrenset til 20 kall/dag -- godt nok for
  utvikling/test, men et betalt abonnement trengs for løpende bruk.
- Momentum/mean-reversion-signalene og backtest-motoren i `backend/app/backtest.py`
  er bygget fra bunnen av basert på kravspesifikasjonen (12-1 måneders momentum,
  z-score mean reversion) -- de er ikke en gjenbruk av et eksisterende
  `quant_toolkit.py`, siden den filen ikke var tilgjengelig i denne økten.
