# AppQuest 2.0 proposal outline (8 pages)

1. **Project & team**: Shohayok · ek number, shob sheba. Team members, track, university/organization.
2. **Executive summary**: One Banglalink number that gives button-phone users study help, verified government guidance,
   alerts and network care for Tk 2/day, built entirely on Applink.
3. **Problem**: 46% of people use feature phones and miss services that need a smartphone (ICT Division, Nov 2025);
   students lack affordable practice; citizens pay brokers for NID, namjari and allowances; rural network problems go unreported.
4. **Solution**: Porashona, Kagoj, Shotorko, Network Care, Career & Reminders, Gram Shohayok, and the Shohayok Agent:
   a tool-calling AI agent (free-tier Gemini/Groq, offline planner fallback) that handles several requests in one
   Bangla/Banglish SMS. Show one Agent Studio screenshot with the tool-call timeline.
5. **Technical implementation**: architecture diagram (docs/ARCHITECTURE.md), offline-first design, trust rules
   (government facts and weather only from tools, guards in code, provenance labels), LLM fallback chain,
   automation engine, tests with a fake LLM server, VPS deployment.
6. **Applink integration**: OTP sign-up, Subscription (action 1/0, base size, charging info), SMS, CaaS (mock tests),
   USSD (5-option menu), and the five callbacks. Include the user flows from the USSD Simulator and Ask Shohayok.
7. **Revenue model & 6-month plan**: Pass Tk 2/day, CaaS Tk 5, USSD Tk 2/menu, sponsors; Banglalink share; projection from
   BL Earnings (state assumptions); launch in flood-prone districts and schools; Gram Shohayok agents; SSC exam season push.
8. **Blank page**: live demo screenshots, test results (37 automated tests), a real phone receiving the Applink OTP.

## Disclosure lines to adapt
- Open source / services: Python standard library, Open-Meteo (weather, free), Google Gemini API and Groq free tiers
  (optional), Banglalink Applink.
- AI tools: state which AI assistants helped write code or text, as the rules require.
- Prior work: state honestly which parts existed before the hackathon started.
