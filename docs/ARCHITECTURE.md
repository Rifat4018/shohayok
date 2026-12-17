# Architecture

```
 Button phone / smartphone                 Banglalink Applink                     Shohayok (your server)
 ─────────────────────────                 ──────────────────                     ──────────────────────
 dials *code#  ─────────────►  USSD ──────► POST /ussd/receive ─────────────────►  core/ussd.py  (menu state machine)
 sends SMS     ─────────────►  SMS  ──────► POST /sms/receive  ─────────────────►  core/brain.py (intent router)
                                                                                     ├─ agent.py      planner + tools (LLM or offline)
                                                                                     │    └─ llm.py   Gemini / Groq tool calling, fallback chain
                                                                                     ├─ career.py     opportunities (source + date)
                                                                                     ├─ personal.py   reminders, study plans, profile (consent)
                                                                                     ├─ porashona.py  quiz, streaks, rank, parents
                                                                                     ├─ kagoj.py      verified gov guides + tracker
                                                                                     ├─ backend.py    weather, network, billing
                                                                                     └─ agents.py     Gram Shohayok referrals
 gets reply   ◄─────────────  /sms/send, /ussd/send ◄──────────────────────────────  core/applink.py (live or mock)
 pays Tk2/day ◄─────────────  Subscription (Applink charges daily)  ── notify ────►  /subscription/notify
 pays Tk5     ◄─────────────  CaaS debit + OTP  ───────────────── notification ───►  /caas/chargingNotification

 core/scheduler.py runs jobs: quiz of the day 07:30 · parent reports Fri 20:00 · prizes Sat 09:00 ·
 Kagoj reminders 10:00 · billing sync 23:30 · weather watch every 30 min ·
 personal reminders every 5 min · career deadline alerts 09:30
```

## Brain answer sources (in order of trust)
| Source | Used for | Cost |
|---|---|---|
| `content` | Government guides, quiz questions | free, verified by a human |
| `rules` | Subscribe, stop, quiz answers, score, parent number, payments | free |
| `offline-kb` | Study questions matched to the FAQ / quiz explanations | free, no internet |
| `local-agent` | Multi-request messages, study plans, reminders, career: offline planner + tools | free |
| `ai-agent` | Same tools, planned and worded by a free-tier LLM (Gemini → Groq) | free tier, capped per user per day |

## Agent loop
1. Router (`brain.py`) keeps fast keyword paths (REG, STOP, QUIZ, A-D answers, OTP, TRACK, single govt request).
2. Anything else, or any message with 2+ requests, goes to `agent.run()`.
3. If an LLM is configured and the user's daily quota allows: system prompt + last turns + 10 tool schemas → model →
   tool calls executed locally → results back → up to 5 rounds → final text. Gemini uses `functionDeclarations`,
   Groq/OpenAI-compatible uses `tools`/`tool_calls`; both are plain `urllib` calls.
4. Any error (429, network, bad output) → next provider → offline planner. The user always gets an answer.
5. Guards after the model: verified government guide added if the model skipped it, verified fee appended if missing,
   markdown removed, length capped for SMS, run logged with tools, provenance, time and tokens (`agent_runs`).

## Data
SQLite (`data/shohayok.db`): subscribers, revenue_events, payments, students, quiz_attempts, doubts,
kagoj_requests, kagoj_trackers, agents, referrals, rewards, inbox, alerts, network_reports, ussd_sessions, jobs, api_log,
opportunities, interests, reminders, profiles, agent_runs.
