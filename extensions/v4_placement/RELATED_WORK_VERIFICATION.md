# Related-work verification (references [1]-[7], the classic DOIs, and SOCA guidelines)

Access date for every source below: **2026-12-01**. Generic User-Agent; no personal data sent.
Sources: Crossref REST API (`api.crossref.org/works/<doi>`), OpenAlex (`api.openalex.org/works/doi:<doi>`), DataCite REST API (`api.datacite.org/dois/<doi>`) for the arXiv (10.48550) and UCI (10.24432) DOIs, arXiv abs pages (`arxiv.org/abs/<id>`) and arXiv HTML full text (`arxiv.org/html/<id>`), MDPI open-access HTML, and Springer journal pages.
Reachability: the arXiv **export API** (`export.arxiv.org/api/query`) returned HTTP 403, so arXiv metadata came from the `arxiv.org/abs` pages and DataCite instead. Crossref returns 404 for 10.24432/C5BW33 because it is a DataCite DOI; DataCite and OpenAlex both resolved it. DBLP was not used.
The reference text compared below is the list in `final paper/enterprise_context_fabric_submission_v3_revised.docx`.

**Note on scope.** This is a bibliographic and reading aid. It is not a system of record. Where a field could not be confirmed from a primary record, it is marked *unverified*.

---

## PART A: Bibliographic verification

### Preprints [1]-[3], [5], [6] (arXiv abs pages, with DataCite for the 10.48550 DOIs)

| Ref | Authors (arXiv) | Title (arXiv) | Status | Version history (UTC) | Cited version | Verdict |
|---|---|---|---|---|---|---|
| [1] 2604.11623 | Charafeddine Mouzouni | Context Kubernetes: Declarative Orchestration of Enterprise Knowledge for Agentic AI Systems | Preprint (cs.AI; cs.SE). Comments: "24 pages, 8 tables, 1 figure, 8 experiments". No journal-ref | v1 13 Apr 2026; v2 14 Apr 2026; **v3 16 Apr 2026** (latest) | v3 | Matches. 10.48550/arXiv.2604.11623 resolves to this work (DataCite) |
| [2] 2604.03430 | Charles Fleming, Guillaume De Saint Marc, Ramana Kompella, Peter Bosch, Vijoy Pandey | Scaling Multi-agent Systems: A Smart Middleware for Improving Agent Interactions | Preprint (cs.MA; cs.NI). No journal-ref | v1 3 Apr 2026; **v2 27 May 2026** (latest) | v2 | Matches. "Cognitive Fabric Nodes (CFN)" is in the abstract, not the title, so keep it out of the title field. DOI resolves (DataCite) |
| [3] 2603.09619 | Vera V. Vishnyakova | Context Engineering: From Prompts to Corporate Multi-Agent Architecture | Preprint (cs.AI; cs.MA). "25 pages, 1 figure" | v1 10 Mar 2026; **v2 13 Mar 2026** (latest) | v2 | Matches. DOI resolves (DataCite) |
| [5] 2602.22302 | Varun Pratap Bhardwaj | Agent Behavioral Contracts: Formal Specification and Runtime Enforcement for Reliable Autonomous AI Agents | Preprint (cs.AI; cs.MA; cs.SE). Comments: "71 pages ... Patent pending. Also available on Zenodo: DOI 10.5281/zenodo.18775393" | **v1 25 Feb 2026** (only version) | v1 | Matches. Optional: the Zenodo DOI is a related record, not a venue |
| [6] 2606.26524 | Ying Li, Yanju Chen, Hongbo Wen, Bosi Zhang, Hanzhi Liu, Peiran Wang, Yu Feng, Yuan Tian | VIGIL: Runtime Enforcement of Behavioral Specifications in AI Agent Skills | Preprint (cs.CR). No journal-ref | **v1 25 Jun 2026** (only version) | v1 | All 8 authors and the order match. DOI resolves (DataCite) |

For each preprint, the year (2026) is the v1 publication date, the version date is the one in the table, and the access date is 2026-12-01. None of the five showed a journal-ref or a published-version DOI on its abs page on the access date, so "Preprint" is correct for all five.

### [4] AgentSpec (DOI 10.1145/3744916.3764546)

- **Crossref:** type proceedings-article; title "AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM Agents"; authors Haoyu Wang, Christopher M. Poskitt, Jun Sun; container "Proceedings of the 2026 IEEE/ACM 48th International Conference on Software Engineering"; event "ICSE '26"; **pages 2938-2950**; publisher ACM; issued/published-print 2026-04-12; **published-online 2026-09-11**; landing URL dl.acm.org/doi/10.1145/3744916.3764546. doi.org returns a 302 redirect.
- **OpenAlex:** same title, authors, and pages, dated 2026-04-12. OpenAlex labels the source "ICSE-Companion". That looks like an OpenAlex venue-matching error, because Crossref names the main proceedings. Cite the Crossref container.
- **arXiv:** 2503.18666 (v1 24 Mar 2025, v2 7 Apr 2025, v3 31 Jul 2025); comment "Accepted by ... ICSE 2026".
- **Verdict:** authors, title, venue, year, pages, and DOI all **match**. The reference's "48th IEEE/ACM International Conference on Software Engineering" is an acceptable rendering. Crossref's wording is "2026 IEEE/ACM 48th International Conference on Software Engineering".
- **Caveat:** Part B for [4] was read from the arXiv v3 full text, not the ACM version of record. The ACM version was not accessed.

### [7] Cravero, Díaz-Villegas, Xiao (DOI 10.3390/app16178887)

- **Crossref:** journal-article; "From Data Quality to Quality of Agentic Data Use: A Conceptual Framework for Agentic Data Engineering"; Ania Cravero, Jorge Díaz-Villegas, Zihao Xiao; *Applied Sciences* **16(17)**, page/article field **8887**; MDPI; published-online **2026-09-07**.
- **MDPI page:** "Appl. Sci. 2026, 16(17), 8887". It is in the Special Issue "AI-Based Data Science and Database Systems, 2nd Edition", and the page has a "Version Notes" link.
- **OpenAlex:** matches, but renders the third author as "Zihao L. Xiao". The MDPI page and Crossref both give "Zihao Xiao", so "Xiao, Z." is correct.
- **Verdict:** **matches**. It is a published journal article, not a preprint.

### Classic-reference DOI spot checks (Crossref, except where noted)

| DOI | Resolves to | Check against the reference list |
|---|---|---|
| 10.1017/S0269888900008122 | Wooldridge & Jennings, "Intelligent agents: theory and practice", *Knowledge Engineering Review* 10(2):115-152, June 1995 | Match |
| 10.24963/ijcai.2024/890 | Guo, Chen, Wang, Chang, Pei, Chawla, Wiest, Zhang, "Large Language Model Based Multi-agents: A Survey of Progress and Challenges", IJCAI-24, pp. 8048-8057 | Match |
| 10.1109/WISE.2003.1254461 | Papazoglou, "Service-oriented computing: concepts, characteristics and directions", pp. 3-12, IEEE Comput. Soc.; event "Fourth International Conference on Web Information Systems Engineering" | Reference is correct. **Crossref metadata defect:** the container-title reads "Proceedings of the 7th International Conference on Properties and Applications of Dielectric Materials", and the issued date is empty. Don't let a reference manager import that container title. Year 2003 comes from the event and is not confirmed by a Crossref date field |
| 10.1007/978-3-319-67425-4_12 | Dragoni, Giallorenzo, Lluch Lafuente, Mazzara, Montesi, Mustafin, Safina, "Microservices: Yesterday, Today, and Tomorrow", in *Present and Ulterior Software Engineering*, pp. 195-216, Springer, 2017 | Match. Editors (Mazzara & Meyer) are **not in the Crossref record**, so they are *unverified* here. The surname is "Lluch Lafuente" (given "Alberto", family "Lluch Lafuente" in Crossref). The reference's "Lafuente, A. L." should be **"Lluch Lafuente, A."** |
| 10.1145/1629175.1629210 | Khatri & Brown, "Designing data governance", *CACM* 53(1):148-152, Jan 2010 | Match |
| 10.1145/3418896 | Christophides, Efthymiou, Palpanas, Papadakis, Stefanidis, "An Overview of End-to-End Entity Resolution for Big Data", *ACM CSUR* 53(6), pp. 1-42 | Match. Published online 2020-12-06; Crossref's print date is 2021-11-30, so 2020 is defensible. **Article 127 is not in Crossref**, so it is *unverified* (the ACM DL page was not accessed) |
| 10.1145/3447772 | Hogan et al. (18 authors, ending Rashid, Rula, Schmelzeisen, Sequeda, Staab, Zimmermann), "Knowledge Graphs", *ACM CSUR* 54(4), pp. 1-37 | Match, all 18 authors. Online 2021-07-02; print 2022-05-31. **Article 71 is *unverified*** (not in Crossref) |
| 10.1007/3-540-44503-X_20 | Buneman, Khanna, Tan, "Why and Where: A Characterization of Data Provenance", LNCS, *Database Theory - ICDT 2001*, pp. 316-330 | Match. Editors (Van den Bussche & Vianu) and the volume number (LNCS 1973) are **not in Crossref**, so they are *unverified* here |
| 10.1145/1084805.1084812 | Simmhan, Plale, Gannon, "A survey of data provenance in e-science", *ACM SIGMOD Record* 34(3):31-36, Sept 2005 | Match |
| 10.24432/C5BW33 (DataCite; Crossref 404) | "Online Retail", UCI Machine Learning Repository, 2015, https://archive.ics.uci.edu/dataset/352. **DataCite creator: "Unknown"**; OpenAlex also lists the author as "Unknown" | **Discrepancy:** the reference gives the author as "Chen, D. (2015)", but the DOI metadata names no creator. The attribution to Daqing Chen comes from UCI's citation convention and is *unverified* against the DOI record. Consider "Online Retail [Dataset]. (2015). UCI Machine Learning Repository" or keep "Chen, D." knowingly |

---

## PART B: Capability questions for [4], [5], [6], [7]

Read: [4] arXiv HTML v3 (full text); [5] arXiv HTML v1 (full text); [6] arXiv HTML v1 (full text); [7] MDPI open-access HTML (full text, including Appendices A and C).

### [4] AgentSpec (Wang, Poskitt, Sun), read from arXiv v3

- **(a) Placement.** Per action, plus state changes and task completion. §3.1 says a trigger "can occur before the execution of an action ..., upon a detected state change in the environment ..., or upon the completion of the current task (i.e., agent finish)". §4: "AgentSpec hooks into three key decision points: before an action is executed (AgentAction), after an action produces an observation (AgentStep), and when the agent completes its task (AgentFinish)". §6.3: "deterministic enforcement at discrete execution checkpoints". Inter-agent handoffs: not stated in what I read.
- **(b) Multi-agent.** Not stated in what I read. The evaluation uses three separate single agents (code, embodied, autonomous driving; §5.1). §4 mentions AutoGen integration "for action events" only.
- **(c) Identity vs. authorization.** Not stated in what I read. §6.2 gives an authorization-style predicate, `!has_access(role, resource)`. A separate check on carried identity or attribution is not described.
- **(d) Evidence/provenance linking answers to tool results.** Not stated in what I read.
- **(e) Repair vs. block.** Both. The enforcements are `user_inspection`, `llm_self_examine`, `invoke_action`, and stop (§3.2, §5.5). §6.2 says "llm_self_examine allow[s] agents to recover from violations by reflecting on their intentions or re-deriving subgoals".
- **(f) Evaluation.** RedCode-Exec: 25 risk categories × 30 cases = 750 risky scenarios, 25 rules (§5.2, §5.4). SafeAgentBench: ten unsafe categories plus one safe category; the total task count is not stated in what I read; safe-task success went from 58.62% to 54.26%. FixDrive/Apollo: 8 law-breaking scenarios, 6 rules. The baseline is the same agent without AgentSpec. RQ2 covers LLM-generated rules (OpenAI o1, with a 1:9 example/test split). RQ4 covers overhead (ms). §6.1 compares with NeMo, GuardAgent, and others qualitatively. **No experiment compares early enforcement with final-only enforcement.**
- **(g) Analytical-reference binding (entity / metric version / time scope).** Not stated in what I read.

### [5] Agent Behavioral Contracts (Bhardwaj), arXiv v1

- **(a) Placement.** Per turn or step. §5.3: "At each agent execution step, the monitor: 1. Evaluates all contract constraints against the current observed state ...". Handoffs between stages are also covered. §5.1: "a pipeline variant that specifies ordered stages, handoff constraints between stages". Def. 4.5 defines a "handoff invariant".
- **(b) Multi-agent.** Yes, for serial composition. §4.3: "chains multiple specialized agents ... into a sequential pipeline". Def. 4.7 gives conditions C1-C4 (interface, assumption discharge, governance consistency, recovery independence). The composition tier is 50 scenarios on a 3-stage loan pipeline (intake, analysis, decision; §6.3). **Caveat:** AgentContract-Bench is "synthetic multi-step execution trace[s] ... it does not involve live LLM inference" (§6.1). The live experiments in §7 use a single financial-advisor contract, so the composition evidence is synthetic. L5 says independence fails when agents share one LLM.
- **(c) Identity vs. authorization.** Not stated in what I read. Governance constraints cover permitted or prohibited actions, for example C3 "access demographic data that pipeline governance forbids". A separate check on carried identity or attribution is not described.
- **(d) Evidence/provenance.** Not stated in what I read. L1 says constraints run on a "structured state dictionary" of pre-computed fields such as `pii_detected`. Sessions are logged as JSON traces (§7.1.5), but linking an answer to tool results is not described.
- **(e) Repair vs. block.** The paper specifies recovery: (P,I,G,R) with fallback chains "ranging from lightweight prompt modifications through autonomy reduction to human escalation and session termination" (§5.4). In E1, "Only soft violations trigger re-prompting; hard violations are structural and are logged without recovery attempts" (§7.1.1). **Important caveat, L3:** "the default recovery strategy is event emission ... out-of-the-box, AgentAssert detects violations but does not correct them."
- **(f) Evaluation.** AgentContract-Bench has 200 synthetic scenarios (5 domains × 100, a governance-stress tier of 50, a composition tier of 50). Live E1 used 7 models from 6 vendors, 10 financial tasks × 3 runs × 2 conditions = 60 sessions per model, 420 sessions of 6 turns each. The abstract reports 1,980 sessions across E1-E4. The baseline is "uncontracted" mode. Note that contracted mode also injects the rules into the system prompt (§7.1.1, Table 6), so the condition mixes enforcement with prompt content. E4 is an ablation. **No comparison of early versus final-only enforcement** in what I read.
- **(g) Analytical-reference binding.** Not stated in what I read.

### [6] VIGIL (Li et al.), arXiv v1

- **(a) Placement.** Before each pending tool call, judged against the whole trace prefix. §III-B: "each pending invocation is checked against the trace prefix; an unsafe verdict blocks it". §III-D: "a failed prohibition or precondition blocks the pending call, and an obligation that waits on a later step is judged when the run ends". So it uses pre-call blocking, plus an end-of-run check for response-type obligations. Inter-agent handoffs: not stated in what I read.
- **(b) Multi-agent.** Not stated in what I read. The policies span "skill specifications, operator-defined constraints, and global rules spanning multiple skills" (abstract), and the RQ4 finding is a "composition-level specification defect" across skills. That is about composing skills, not multiple agent roles.
- **(c) Identity vs. authorization.** Not stated in what I read for principal or agent identity. VIGIL tracks **artifact** identity ("preserving cross-call identity through value bindings", §III-B), not who is acting. §VIII contrasts VIGIL with policy languages that "operate at the resource-authorization level: they decide whether a principal may perform an action".
- **(d) Evidence/provenance.** Partly. VIGIL checks value flow between tool calls ("cross-call value flow", abstract; "recovering the data flow and artifact identities", §III-B) and returns an unsat-core "localized witness". Validating that a final *answer* is supported by tool results is not stated in what I read.
- **(e) Repair vs. block.** Block only. Recovery is left to the deployment. §VI: "the runtime's pre-execution hook denies the call ... The deployment then halts the run, asks for user approval, or rolls the sandbox back ... and lets the agent replan: Vigil decides whether the pending operation is safe, and the deployment chooses how to proceed."
- **(f) Evaluation.** SB+SI has **152 labelled executions (72 violating, 80 benign)** from SkillsBench and Skill-Inject (the latter replayed in Claude Code with claude-sonnet-4-6). Cross-benchmark checks use AgentDojo and SafeAgentBench (cases reused, not native metrics). Baselines are **AgentSpec** (action-boundary), **Progent** (per-tool-call allowlists), and an **LLM-as-judge** (claude-opus-4-6, whole trace). Results: 69/72 detected with 8 FP, F1 92.6% against 57.6%, 50.3%, and 76.8%. RQ2 ablates argument grounding and policy structure. RQ4 covers 216 real skill-bundle executions, with 34 confirmed violations out of 44 alerts. This is a comparison of **trace-grounded versus action-boundary versus whole-trace-judge checking**. It is not an early-versus-final-only placement comparison, and it scores detection on recorded traces rather than downstream task completion. **Small internal inconsistency:** the abstract says "false-positive rate below 10%", but 8/80 is exactly 10.0%.
- **(g) Analytical-reference binding.** Not stated in what I read. It binds artifact values across calls, not entity, metric version, or time scope.

### [7] Cravero, Díaz-Villegas, Xiao, *Applied Sciences* 16(17) 8887

- **(a) Placement.** Pre-execution and post-execution validation of each generated artifact. §6.6 Pre-Execution Validation covers authorization, canonical metrics, grain/join, temporal roles, tools, and similar checks. §6.9 Post-Execution Validation and Evidence Reconciliation checks "correspondence between the generated narrative and execution results". Inter-agent handoffs: not stated in what I read.
- **(b) Multi-agent.** Not stated in what I read as part of the framework or the evaluation. The four "multi-agent" mentions are in related work and references, for example "secure multi-agent monitoring [53]" in §9.8 and the appendix table. The prototype has one analytics agent (§7, Appendix A).
- **(c) Identity vs. authorization.** Partly addressed, as design text, not as a separately measured check. §6.8: "The execution identity should be separated from the user's personal credentials". §6.3: the contract is bound to "the task, agent, requester, and execution environment". The YAML has `execution_identity: analytics_agent_readonly`. §4.7 names "agent identity" as one of the fragmented concerns. A check that a *carried* identity or attribution survives across roles, scored separately from authorization, is not stated in what I read.
- **(d) Evidence/provenance.** Yes, in the design. §6.9: "Important claims, numerical values, and recommendations should therefore be linked to identifiable execution results or validation evidence." §5.4 describes Agentic Data Provenance as a W3C PROV profile. §9.4 lists evidence and provenance metrics. In the prototype, the nine traces were stored in a provenance table (§7.9). Appendix C says the 40-record benchmark "did not systematically preserve the same query-level provenance depth".
- **(e) Repair vs. block.** Both. §6.7 covers bounded repair, clarification, or escalation. In the §7.9 prototype, "the metric error was repaired and executed, the incompatible-grain query was blocked after unsuccessful repair, and the sensitive-attribute query was blocked immediately."
- **(f) Evaluation.** There are two separate evaluations, and Appendix C says they are distinct. (i) A Databricks prototype: 3 questions × 3 conditions (Prompt Only, Contract Only, Full Framework) = 9 executions (§7.9, Appendix A). (ii) A controlled benchmark: **10 cases** (6 should be blocked, 4 allowed) × **4 conditions** (Prompt Only, Contract Only, Validation Without Repair, Full Framework) = **40 execution records** (Appendix C). Table A9 gives governed-decision accuracy of 40%, 40%, **70%**, and **50%**. Full Framework (with repair) did *worse* than Validation Without Repair: critical-violation blocking recall was 3/6 against 5/6. The authors say "these preliminary findings do not establish generalized improvements". Early versus final-only placement is not compared. The conditions vary context and enforcement, not where enforcement sits.
- **(g) Analytical-reference binding.** **Yes, substantially.** §5.2 example: "use the canonical metric net_sales, preserve the order-line grain ..., apply the fiscal-quarter temporal role, follow approved join paths". §6.3: "The binding must preserve the exact versions of the contract and referenced artifacts, including semantic definitions ...". §5.6 calls for "explicit version binding". §6.10 says the response reports "the canonical metric, contract version, execution identifier". Pinning a specific *entity* (for example, a product/stock id) is not stated in what I read. Metric, metric/contract version, and temporal role are covered.

---

## Implications for the manuscript (paragraphs 26-27, v3)

These are reasoning to inform the revision, not findings.

1. **The [5] multi-agent composition claim is supported.** Consider noting that the composition evidence is on synthetic traces (§6.1) and that recovery is monitoring by default (L3).
2. **The [6] call-order and argument claim is supported** ("temporal dependencies, argument constraints, and value-flow conditions"). VIGIL also tracks cross-call **value flow and artifact identity**, so "cross-call constraints are prior concepts" is accurate. Don't describe VIGIL as lacking cross-call data linkage.
3. **[7] overlaps the claimed ECF distinction on "pinned analytical references".** [7] binds canonical metric, contract and semantic-definition versions, and temporal role, and it links claims to execution results. The defensible differences, based on what I read, are entity pinning; carried identity across **two roles** measured separately from authorization; multi-role continuity; and controlled measurement of the trade-off between rejection cost and completion. [7] is single-agent and conceptual, with 9 + 40 executions.
4. **No reference among [4]-[7] reports an early-versus-final-only placement comparison** in what I read. VIGIL's baseline comparison is the nearest: action-boundary checking against a whole-trace judge.
5. **The "published at ICSE 2026" claim for [4] is confirmed** by Crossref (pp. 2938-2950, ACM).

## Reference-list fixes found

- [11] "Lafuente, A. L." should be "Lluch Lafuente, A." (Crossref family name "Lluch Lafuente").
- [23] The DOI metadata lists the creator as "Unknown" (DataCite/OpenAlex). "Chen, D." is not supported by the DOI record.
- [13] Article 127, [14] Article 71, the [11] editors, and the [17] editors and LNCS 1973 are *unverified* because these fields are absent from Crossref. The pages and DOIs are confirmed.
- [10] Correct as written. Warn co-authors and tools about the bad Crossref container-title.
- [2] Correct. Keep "Cognitive Fabric Nodes" out of the title.

---

## PART C: SOCA (Springer) author guidelines

Sources (fetched 2026-12-01; HTTP 200 after Springer's cookie redirect):
- https://link.springer.com/journal/11761/submission-guidelines
- https://link.springer.com/journal/11761/ethics-and-disclosures
- https://link.springer.com/journal/11761 (journal home; schema.org metadata lists ISSN "1863-2386" and "1863-2394", and the page shows Electronic ISSN 1863-2394)

`https://link.springer.com/journal/11761/editorial-policies` returned 404.

| Item | Quoted text (submission-guidelines URL unless noted) |
|---|---|
| **Length** | "Manuscripts should be no longer than 14 pages, including all text, figures, and references in the final, two column format of the journal." |
| **Template** | "Manuscripts should be submitted in LaTeX. We recommend using Springer Nature's LaTeX template and choosing the formatting option "[iicol]". The submission should include the original source (including all style files and figures) and a PDF version of the compiled output." / "Word files are also accepted." / "For LaTeX submissions we encourage authors to use the Springer Nature LaTeX template". The page does not name "sn-jnl" explicitly; it is the Springer Nature Article Template, and sn-jnl.cls is that template's class, but that last link is my inference, not page text |
| **Source files** | "Failing to submit a complete set of editable source files will result in your article not being considered for review." |
| **Abstract** | "Please provide an abstract of 150 to 250 words. The abstract should not contain any undefined abbreviations or unspecified references." |
| **Keywords** | "Please provide 4 to 6 keywords which can be used for indexing purposes." |
| **Headings** | "Please use the decimal system of headings with no more than three levels." |
| **Reference style** | "Reference citations in the text should be identified by numbers in square brackets." The reference-list examples use Springer basic author-year formatting (e.g. "Gamelin FX, Baquet G, ... (2009) ... Eur J Appl Physiol 105:731-738. https://doi.org/..."). "If available, please always include DOIs as full DOI links". "Authors preparing their manuscript in LaTeX can use the bibliography style file sn-basic.bst". "The list of references should only include works that are cited in the text and that have been published or accepted for publication." That last sentence bears on the arXiv preprints [1]-[3], [5], [6]; how strictly the journal applies it is unverified |
| **Declarations** | "The following statements should be included under the heading "Statements and Declarations" ... submissions that do not include relevant declarations will be returned as incomplete." / "Competing Interests: Authors are required to disclose financial or non-financial interests ..." / "The above should be summarized in a statement and placed in a 'Declarations' section before the reference list under a heading of 'Funding' and/or 'Competing interests'. Other declarations include Ethics approval, Consent, Data, Material and/or Code availability and Authors' contribution statements." / Data transparency: "All authors are requested to make sure that all data and materials as well as software application or custom code support their published claims". So funding, competing interests, data availability, and code availability are all named |
| **Funding** | "Funding: Research grants from funding agencies (please give the research funder and the grant number) ..." Sample: "No funding was received for conducting this study." Also "Acknowledgments of people, grants, funds, etc. should be placed in a separate section on the title page." |
| **AI use** | "Large Language Models (LLMs), such as ChatGPT, do not currently satisfy our authorship criteria ... Use of an LLM should be properly documented in the Methods section (and if a Methods section is not available, in a suitable alternative part) of the manuscript. The use of an LLM (or other AI-tool) for "AI assisted copy editing" purposes does not need to be declared." Generative-AI images: "Please check Springer's policy on generative AI images". There is no separate "AI-use statement" heading; the disclosure goes in Methods |
| **Title page** | Requires author names, affiliations, a corresponding-author e-mail, and ORCID if available. So the submission is **not anonymized** |
| **Review model** | Ethics-and-disclosures page: "Research content published in this journal is peer reviewed (single-anonymous)." That means single-blind; author identity is visible to reviewers. The submission-guidelines page only mentions blind review generically ("single or double blind peer review"), as a template sentence |
| **Revision window** | "Manuscripts which are returned to the authors for revision should be sent back within 8 weeks; otherwise they will be considered withdrawn." |
| Journal home (context) | Editors-in-Chief Kuo-Ming Chao, Jen-Yao Chung, Kwei-Jay Lin; JIF 2.0 (2025); median submission-to-first-decision 15 days (as displayed on 2026-12-01) |

**Consequence for this manuscript.** The review is single-anonymous, so the anonymous 4open.science link and author-blinding are not required. A real repository link and an author block are expected. Both are reasoning, not stated policy.
