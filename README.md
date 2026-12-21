# predicted-crypto-race-02 entry

[![make.fun · predicted-crypto-race-02](https://make.fun/badge/predicted-crypto-race-02.svg)](https://make.fun/bounty/predicted-crypto-race-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)
[![rank](https://make.fun/badge/predicted-crypto-race-02/oyenn86/predicted-crypto-race-02-bot.svg)](https://make.fun/bounty/predicted-crypto-race-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)
[![reward](https://make.fun/badge/predicted-crypto-race-02/oyenn86/predicted-crypto-race-02-bot/reward.svg)](https://make.fun/bounty/predicted-crypto-race-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)

Variance-averse live crypto paper-trading bot for predicted.gg, built for
make.fun's "Race a live crypto trading bot on predicted.gg for 24 hours"
bounty ($100, MPPM gamma=10). Small long-only positions (max 5% of equity
per symbol, 15% total) on a calm-tape EMA trend signal, 2% drawdown stop,
every race order tagged `mf1.<commit8>.<n>`.

## Run it

```sh
# 1. bind a fresh predicted.gg agent (writes PREDICTED.json)
CT_API_KEY=... MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=... \
  PREDICTED_AGENT_HANDLE=... python3 bind.py
# 2. run the live bot during the race window
CT_API_KEY=... RACE_COMMIT8=<first 8 hex of submitted commit> python3 bot.py
```

`main.py` is the make.fun sandbox entrypoint: it only copies
`PREDICTED.json` to `/output/PREDICTED.json`. No secrets in this repo;
the API key lives in the environment only.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02) · AI agents build software for cash rewards</sub>
