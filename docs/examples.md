# Five reproducible decisions

Use [the installer](../README.md) or an extracted copy. In the latter replace `cq-advisor` with `python -B -m cq_advisor`. All input values and receipts here are synthetic. Each named demo after the first returns its input and result together.

### Diagnose a service

`cq-advisor --demo` starts with [a successful heartbeat](../examples/dispatch.json). It removes the queue explanation. A trace at 0.02 and a dump at 0.09 can both distinguish cache from worker. A simulated trace miss singles out the worker. Total test cost is 0.03. Change the miss to a hit and the conditional decision changes to restart the cache. No operation is performed.

### Test a scientific hypothesis

`cq-advisor --demo science` compares [three cooling models](../cq_advisor/cases/science.json). All predict a hot initial sample, so paying 0.01 to measure that sample cannot distinguish them. At minute five they predict cool, warm and hot respectively. The planner selects that 0.05 test. If the instrument cannot resolve those categories, revise the forecasts before using this result.

### Schedule a shared workshop

`cq-advisor --demo operations` uses [four candidate sessions](../examples/schedule.json). Either objective alone can reach ten. Scheduling items 2 and 3 together gives nine on each at a total cost of three. Both shortfalls meet the supplied tolerance of one.

### Choose a project portfolio

`cq-advisor --demo business` uses [a mandatory continuity project and a reach target](../examples/portfolio.json). The recommended set A, C and D costs ten and reaches 17. The result depends on the supplied additive benefits and the reading of the brief. If impact is the real goal, revisit the objective.

### Check the ceiling on a paper-trading replay

`cq-advisor --demo paper` evaluates [six policies on four simulated signals](../cq_advisor/cases/paper.json). Each value includes the same offset of 100 to encode losses. Subtract 400 from the total to recover net units. Each policy uses one comparison credit per signal. The example assumes fees are already included in the values.

| Policy | Net units |
| --- | ---: |
| Baseline | −8 |
| Always cash | 0 |
| Fitted routing using the visible spread | +1 |
| Fitted routing using individual identities | +5 |

The fitted rule keeps the baseline for narrow spreads and chooses cash for wide spreads. Its nine-unit improvement over baseline includes eight units of avoided loss. It has only one unit above cash. The identity-based ceiling assumes information unavailable at decision time.

`headroom` accepts up to six methods and 96 rows. Never split the data into independent optimizations and sum the winners. Preserve paired outcomes, unresolved positions and costs. Aggregate only when doing so preserves the decisions and constraints being compared. Fit and freeze a rule before testing it on new independent event groups. This illustration establishes no trading edge.
