"""Loads realistic demo data for every service (used by the 'Load demo data' button and tests)."""
from . import agents, applink as al, backend as be, career, kagoj, porashona, rewards

DEMO_MESSAGES = [("8801911000101", "HSC exam 20 din por, physics e durbol, routine baniye dao"),
                 ("8801911000102", "kal sokal 7ta remind koro biology porte"),
                 ("8801911000103", "scholarship ache?"),
                 ("8801911000104", "photosynthesis kothay hoy?")]


def load_all():
    be.seed_history()
    porashona.seed_demo()
    kagoj.seed_demo()
    agents.seed_demo()
    rewards.seed_demo()
    try:                                   # queue last week's prizes for the demo (mock provider: nothing sent)
        rewards.close_week(al.MockProvider(be.load_config()))
    except Exception as e:
        be.log("app", "seed", f"prize week skipped: {e}")
    if not career.stats()["samples"]:
        career.seed_samples()
    try:                                   # real runs of the offline agent engine (no network, no SMS)
        from . import agent
        cfg = be.load_config()
        cfg["ai"]["chain"] = []
        for sid, text in DEMO_MESSAGES:
            agent.run(sid, text, al.MockProvider(cfg), cfg)
    except Exception as e:
        be.log("app", "seed", f"agent demo skipped: {e}")
    be.log("app", "seed", "Demo data for Porashona, Kagoj, Career, Gram Shohayok, alerts and network loaded "
                          "(opportunities are labelled SAMPLE)")
