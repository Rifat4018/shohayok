# Shohayok · সহায়ক
**Ek number, shob sheba: one Banglalink number for every service, on any phone, without internet.**

> **AppQuest 2.0 · Team KnightRiders (AIUB) · Applink status: LIVE.** SP account `rifat4018` (SPP_010484) and app
> `APP_019311` were approved on 17 Dec 2026. The API key was received on 21 Dec 2026, and Shohayok now runs in live mode
> with keyword `4635` on short code `21213`. Implemented APIs: SMS, OTP, Subscription, CaaS. Callbacks: `/sms/receive`,
> `/subscription/notify`, `/caas/chargingNotification`. Without a key the same code runs in a clearly labelled demo mode.
>
> **Disclosure:** all code was written during the hackathon. Open-source and services used: Python standard library,
> Open-Meteo, optional Gemini and Groq free tiers, ngrok. AI coding assistants helped write code and documents; the
> team reviewed and tested everything.

Almost half of Bangladesh still uses button phones. Apps like 10 Minute School, the NID portal or ChatGPT need a
smartphone and data. Shohayok brings the most useful of those services to **SMS and USSD** through Banglalink's
**Applink** platform for **Tk 2/day**, and Banglalink earns from every taka.

| Service | What people get | How they use it |
|---|---|---|
| **Porashona** (students) | Daily SSC/HSC quiz, AI/offline answers to study questions, streaks, weekly rank, sponsored prizes, **weekly progress SMS to parents**, paid mock tests | SMS `QUIZ`, ask any question, USSD menu 1 |
| **Kagoj** (citizens) | Verified step-by-step guides for NID correction, birth registration, land mutation (namjari), old age allowance, e-passport, plus **reminders for the next step** | SMS `NID`, `namjari`, `bhata`… or USSD menu 2 |
| **Shotorko** (alerts) | Heavy rain, heat, storm and river-rise alerts in Bangla + English | Automatic, SMS `WX <district>`, USSD menu 3 |
| **Network Care** (Banglalink) | Customers report weak signal by area → ranked fix list for the network team | SMS `NET <area>`, USSD menu 4 |
| **Career & Reminders** | Jobs, scholarships, admissions and trainings (each with source and deadline), deadline alerts, personal SMS reminders, exam study plans | `scholarship ache?`, `exam 20 din por routine dao`, `kal 7ta remind koro…` |
| **Prize Challenge** (daily habit) | 5 questions a day (same for everyone), coins, streak bonus, weekly Banglalink-recharge prizes for the top 10, district battle, coins buy a free mock test or extra AI answers | SMS `PLAY`, `TOP`, `COINS`, `REDEEM MOCK`, USSD menu 6 |
| **Gram Shohayok** (growth) | Village agents sign up neighbours with a code and earn commission | SMS `AGENT`, `JOIN GS1234` |

## Shohayok Agent (real LLM, free tier, optional)
One SMS can hold several requests: *"HSC exam 20 din por, physics e durbol. Sylhet e brishti hobe? routine baniye dao"*.
The **Shohayok Agent** plans, calls tools (weather, government guide, study plan, reminder, quiz, opportunities,
network report, account, mock-test purchase) and writes one short SMS.

| Engine | When | Cost |
|---|---|---|
| **LLM agent** with tool calling: Google Gemini (free tier) → Groq (free tier) | a free key is added on **Applink & AI** | free tier; limited per user per day (Free 3, Pass 10) |
| **Offline planner** (same tools, rule-based) | no key, no internet, rate limit hit or model error | free |

Trust rules are enforced **in code**: government steps and fees come only from the verified guides (the agent adds the
verified fee if a model leaves it out); weather only from the forecast tool; opportunities always show source and
deadline, and demo items say **SAMPLE**; missing details (exam date, time, district) make the agent ask, not guess.
Every answer shows its provenance (live data, verified KB, offline notes, AI wording). **Agent Studio** shows each
plan and tool call step by step.

## Run it (nothing to install)
1. Install Python 3.9+ from python.org (tick "Add python.exe to PATH"; tcl/tk is included).
2. **One click (Windows):** double-click **`Shohayok.pyw`**. To put icons on your Desktop, double-click
   **`Create desktop shortcuts.bat`** once. If double-clicking does nothing, use **`Start Shohayok.bat`** (it shows errors).
3. **VS Code:** press **F5** and pick *Shohayok: start screen*, *Banglalink / Operator* or *Customer app*
   (or open `run.py` and press ▶). Terminal: `python run.py`, `python run.py --admin`, `python run.py --customer`.
4. The start screen asks **who is using Shohayok**:
   - **Banglalink / Operator** → control center (create a PIN the first time). Click **Load demo data** on Overview.
   - **Customer** → sign in with a Banglalink number and a 6-digit SMS code (shown on screen in demo mode).
     Home, Ask (AI agent), Play (Prize Challenge), Services (govt, weather, network, jobs), Me (Pass, reminders).

Without an Applink key the app runs in **demo mode**: everything works, but nothing is sent or charged.
After you add the key on **Applink & AI**, it uses the real Applink API automatically.

## Applink APIs used
OTP (`/otp/request`, `/otp/verify`) · Subscription (`/subscription/send`, `/query-base`, `/getSubscriberChargingInfo`) ·
SMS (`/sms/send`) · CaaS (`/caas/direct/debit`, `/caas/otp/verify`) · USSD (`/ussd/send`), plus callbacks on
`/ussd/receive`, `/sms/receive`, `/subscription/notify`, `/caas/chargingNotification` and `/sms/report`.

## Project layout
```
run.py                 start screen → operator control center (19 pages) or customer app
Shohayok*.pyw          one-click launchers (no terminal window); Start Shohayok.bat shows errors
run_server.py          production server: Applink callbacks + automations, no window
shohayok/core/         brain (router), agent (LLM + offline planner, tools), llm (Gemini/Groq tool calling),
                       porashona, kagoj, career, personal (reminders, study plans), agents, ussd, server,
                       scheduler, applink (live + mock), backend (database, weather, revenue model), demo
shohayok/ui/launcher.py   start screen, operator PIN, customer SMS-code login
shohayok/ui/customer.py   customer app (Home, Ask, Play, Services, Me)
shohayok/ui/           kit (themes, icons, charts, map, phone), app, base, pages/
shohayok/content/      quiz_bank.json, study_faq.json, gov_services.json  ← edit in Content Studio
tests/                 python -m unittest discover tests
docs/                  ARCHITECTURE.md, BUSINESS.md, PROPOSAL_NOTES.md, DEPLOY.md
deploy/                systemd service + Dockerfile for a VPS
data/                  created on first run: config.json (keys!) and shohayok.db, never commit
```

## Going live
See `docs/DEPLOY.md`: create the Applink app, paste the App ID and API key, run `run_server.py` on a VPS
(or `ngrok http 8080` for testing), and give Applink the five callback URLs.

## Honest limits
- Risk levels are indicative; official warnings come from BMD and FFWC.
- Government guides are information only; the e-passport fee is not verified in this build (flagged in the app).
- Earnings figures are projections from editable assumptions, not measured results.
- The LLM agent is optional and off by default. Free tiers have low, changing limits and the provider may use free-tier
  data to improve its products, so do not send personal data you would not share; for production, plan a paid tier
  or keep the offline planner as the main engine.
- Prize Challenge: prizes are skill-based (no random draw) and the pool is a fixed % of real earnings, scaled down
  when revenue is small. Applink has no recharge API, so the operator sends each recharge and records its reference.
  Check the contest rules with Banglalink/BTRC before launch, especially if prizes are limited to paying users.
- Opportunity items in the demo are SAMPLE data. Real items must be added from real circulars with source and date.
