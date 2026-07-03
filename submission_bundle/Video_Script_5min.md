# 5-Minute Demo Video Script

**Hard limit: 5:00.** Rehearse once to confirm timing. Record screen at 1080p. Speak to the camera or voice-over; keep the playground and editor visible during the demo.

Legend: **[SHOW]** = what is on screen. **[SAY]** = narration.

---

### 0:00–0:30 — Problem

**[SHOW]** Title slide: "Marketplace Arbitrage Decision Agent." Then a quick shot of a spreadsheet or a list of products.

**[SAY]** "Resellers make money by buying products and reselling them on marketplaces. The hard part is the decision. For every product they have to judge, before spending money, will this sell, and will it sell at a profit. That means combining price, fees, demand, and selling restrictions, by hand, one item at a time. It is slow, error-prone, and risky."

### 0:30–1:00 — Why agents

**[SHOW]** Simple bullet slide: fetch data → check eligibility → compute profit → judge demand → decide.

**[SAY]** "This is not a single-prompt problem. It needs a sequence of steps, exact math, a judgment on demand, and human oversight on the biggest buys. That is exactly what an agent does well. So I built one."

### 1:00–2:00 — Architecture

**[SHOW]** `architecture.png` full screen, then the `app/agent.py` file in the editor.

**[SAY]** "The agent is an ADK 2.0 graph. It validates the product, then fetches price history, sales-rank, fees, and restriction status from an MCP server. Gated items are passed immediately. Profit is computed by a deterministic tool, never by the model, so the numbers are always correct. A Gemini model then scores demand risk. Finally a router decides: buy, pass, or escalate to a human. The data layer is synthetic in demo mode, but a real provider drops in behind the same MCP interface."

### 2:00–3:30 — Live demo

**[SHOW]** The local playground in the browser. Run three products in sequence.

**[SAY + SHOW]**
- "First, a clear winner." Submit an ASIN that returns BUY. **[SHOW]** the net profit, ROI, and the BUY decision.
- "Next, a restricted item." Submit a gated ASIN. **[SHOW]** it routing straight to PASS with the restriction reason.
- "Now a borderline, high-capital deal." Submit one that triggers ESCALATE. **[SHOW]** the agent pausing for human approval, then click approve and show it resume.

**[SAY]** "Notice the math is exact, the gated item is refused, and the expensive decision is handed to a human. That is autonomous reasoning with oversight."

### 3:30–4:15 — Security

**[SHOW]** Terminal. Attempt a commit with a hardcoded fake key.

**[SAY]** "Security is built in. Watch what happens when a key is hardcoded." **[SHOW]** the Semgrep pre-commit hook blocking the commit. Then move the key to an environment variable and commit successfully. **[SHOW]** `threat_model.md` briefly.

**[SAY]** "The scanner blocks the secret before it can ever leave the machine, and a STRIDE threat model documents the risks."

### 4:15–5:00 — Build and close

**[SHOW]** Antigravity IDE with the project; a one-line eval result.

**[SAY]** "I built this with Google Antigravity, the Agents CLI, and ADK 2.0, using Gemini models throughout. On the evaluation set it matched the expected decision on [N] of 10 scenarios. Next steps are a live data provider and additional marketplaces. Thanks for watching."

---

## Shot checklist before recording

- [ ] Playground running with three pre-chosen ASINs (BUY, PASS-gated, ESCALATE) tested in advance
- [ ] `architecture.png` ready
- [ ] Terminal staged for the Semgrep block demo
- [ ] `threat_model.md` open in a tab
- [ ] Eval number known and stated
- [ ] Total runtime under 5:00
