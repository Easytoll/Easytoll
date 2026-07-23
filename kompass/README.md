# Kompass

Kvantitativ aksjeanalyse for Oslo Børs: syklus-bevisst fundamental verdivurdering
(EPV/DDM med CAPM-diskonteringsrente) og et regelbasert, rent matematisk
momentum/mean-reversion-rammeverk med backtest, servert via en Python/FastAPI-
backend til en React-frontend.

**Helt gratis å drifte** -- ingen API-nøkkel, ingen abonnement, ingen registrering.

## Arkitektur

```
kompass/
  backend/            FastAPI + Yahoo Finance-integrasjon + all finansmatematikk
    app/
      data_provider.py   Yahoo Finance-klient. Feiler eksplisitt, gjetter aldri manglende tall.
      valuation.py       CAPM, syklus-normalisert EPS, EPV, Gordon Growth/DDM (kommenterte formler)
      backtest.py        Momentum (12-1 mnd) og mean-reversion (z-score) signaler + backtest-motor
      tickers.py         Statisk katalog over alle Oslo Børs-tickere (til søk/autocomplete)
      main.py            REST-endepunkter
  frontend/           React (Vite), instrumentpanel-estetikk
    src/
      lib/valuation.js   Speiler valuation.py 1:1 for live slider-oppdatering
      components/        Sliders, steg-for-steg-visning, prishistorikk, backtest-panel, tickersøk
```

### Tickerkatalog: hele Oslo Børs

`GET /tickers` server en katalog over alle ~294 selskaper notert på Oslo Børs
(hentet fra `app/data/oslo_bors_tickers.csv`, en brukerlevert eksport datert
2026-07-23), slik at søkefeltet i frontend kan foreslå ethvert notert selskap
mens du skriver -- ikke bare et fåtall hardkodede tickere. Denne filen er kun
en statisk katalog for søk (ticker + selskapsnavn) -- kurs/markedsverdi i CSV-en
er et øyeblikksbilde og brukes ALDRI som finansdata; `/analyze` og `/historical`
henter alltid ferske tall fra Yahoo Finance for den valgte tickeren.

Oslo Børs noterer og strykes selskaper løpende, så denne listen blir foreldet
over tid -- erstatt `app/data/oslo_bors_tickers.csv` med en fersk eksport når
det trengs (samme kolonneformat: `Nr,Ticker,Selskap,...`).

### Datakilde: Yahoo Finance (gratis, ingen nøkkel)

Byttet fra en betalt leverandør (EODHD) til Yahoo Finance fordi kravet er at
løsningen skal koste null kroner å drifte. Kompass kaller Yahoos
chart-/quote-endepunkter (`query1/query2.finance.yahoo.com`) direkte med
`httpx` -- ingen registrering, ingen API-nøkkel.

**Viktig forbehold, les dette:**

- Dette er et **uoffisielt, ikke-dokumentert API**. Yahoo kan endre eller
  blokkere det uten varsel -- samme grunnlag `yfinance`-biblioteket bruker,
  bare kalt direkte i stedet for via det biblioteket (som avhenger av en
  nettleser-TLS-imitasjonslag, `curl_cffi`, som ikke fungerer bak
  TLS-inspiserende proxyer -- derfor hånd-rullet i stedet for et avhengighet
  på `yfinance`).
- **Årlig fundamentaldata er begrenset til ca. 4 regnskapsår** på Yahoos
  gratisnivå (verifisert direkte mot Equinor: 2022-2025). Det opprinnelige
  målet om 10-års syklus-normalisert EPS blir dermed reelt sett et
  4-års-vindu for de fleste tickere. Appen skjuler ikke dette -- se
  `normalize_years_used` i API-svaret og advarselen som vises i UI-et når
  færre år enn forespurt er tilgjengelig.
- **Utbyttehistorikk er derimot rik**: hentes fra faktiske utbyttebetalinger
  i priskurven (ikke fra regnskapstall), og strekker seg typisk 15-20+ år
  tilbake -- brukes til vekstrate-estimatet (DPS-CAGR) og vises i
  `dps_history`.
- **Valutahåndtering**: enkelte selskaper (f.eks. Equinor) rapporterer
  regnskapstall i én valuta (USD) mens aksjen handles i en annen (NOK).
  Kompass oppdager dette (`financialData.financialCurrency` vs.
  `price.currency`) og konverterer nettoresultatet med den historiske
  valutakursen nærmest hvert regnskapsårs slutt -- ikke dagens kurs, som
  ville forvrengt normalisert EPS for gamle år. Se
  `data_provider.py:extract_annual_net_income_series`.
- **Ingen offisiell rate-limit-dokumentasjon.** Vær grei med antall kall;
  Yahoo kan midlertidig blokkere en IP ved for aggressiv bruk (appen viser
  da en tydelig feilmelding, ikke et gjettet tall).

**Beta:** hentes ikke fra noen leverandørs oppgitte tall. Kompass beregner
beta selv via lineær regresjon av ukentlig aksjeavkastning mot
OSEBX-indeksen (`OSEBX.OL` på Yahoo) -- formelen ligger i kildekoden
(`app/valuation.py:compute_beta`), ikke bare i UI-teksten.

## Oppsett

### 1. Backend

```bash
cd kompass/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

Ingen `.env`-fil er nødvendig (ingen nøkkel å sette inn). `.env.example`
viser kun valgfrie overstyringer (indeksticker, CORS-origin) -- kopier den
til `.env` kun om du vil endre disse standardverdiene.

Backend kjører nå på `http://localhost:8000`. Sjekk `http://localhost:8000/docs`
for interaktiv API-dokumentasjon.

### 2. Frontend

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
- `GET /tickers?query=` -- katalog over alle Oslo Børs-tickere (valgfritt
  filtrert på ticker/selskapsnavn), brukt av søkefeltets autocomplete.

## Finansmatematikk (se `backend/app/valuation.py` for kommentert kildekode)

- **CAPM**: `r = Rf + β × ERP`
- **Syklus-normalisert EPS**: gjennomsnitt av `nettoresultat_i / aksjer_utestående_nå`
  over de siste N (standard 10, i praksis ofte ~4 pga. Yahoo sitt gratisnivå)
  rapporterte regnskapsårene -- bruker dagens aksjeantall konsekvent for å
  nøytralisere effekten av tilbakekjøp/emisjoner.
- **Earnings Power Value**: `EPV = EPS_brukt / r`
- **Gordon Growth / DDM**: `V0 = D0 × (1 + g) / (r - g)`, krever `r > g`

Feilhåndtering: mangler et selskap utbytte, flerårige regnskapstall, eller
kan beta ikke beregnes pålitelig, vises dette eksplisitt i UI (advarsel eller
"N/A" med begrunnelse) -- appen gjetter aldri et tall den ikke har.

## Kjente begrensninger

- Se forbeholdene under "Datakilde" over -- spesielt det korte
  fundamentaldata-vinduet (~4 år) og at dette er et uoffisielt API som kan
  slutte å fungere uten varsel.
- Momentum/mean-reversion-signalene og backtest-motoren i `backend/app/backtest.py`
  er bygget fra bunnen av basert på kravspesifikasjonen (12-1 måneders momentum,
  z-score mean reversion) -- de er ikke en gjenbruk av et eksisterende
  `quant_toolkit.py`, siden den filen ikke var tilgjengelig i denne økten.
- Verifisert i praksis mot `EQNR.OL`: selskapsinfo, 10 års kurshistorikk
  (2511 handelsdager), beta-regresjon (β≈1.50), utbyttehistorikk tilbake til
  2002, EPV/DDM-beregning, og backtest av begge strategier -- alt fungerte
  mot ekte, live data uten API-nøkkel.
