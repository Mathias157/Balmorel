# Balmorel

Pan-European, sector-coupled energy system model. This glossary currently
covers the backcasting work: validating Balmorel against a historical year.

## Backcasting

**Backcast**:
A Balmorel run of a past year with historical inputs, whose results are
compared against observed ENTSO-E data to validate the model.
_Avoid_: Hindcast, historical run

**Backcast year**:
The single historical calendar year a backcast represents. It is also the
model year `Y` of that run; each backcast year is a separate run.
_Avoid_: Base year, weather year (a different concept)

**Backcast calendar**:
The mapping from a backcast year's real dates to Balmorel's 52 seasons × 168
terms: S01 starts on the year's first Monday, and the days outside the 52 full
weeks are dropped.
_Avoid_: Time index, timeslice mapping

**Backcast preprocessing**:
Turning raw historical data for a backcast year into Balmorel input data.
_Avoid_: Backcast validation (that is the comparison step, after the run)

**Backcast validation**:
Comparing a backcast's results with observed ENTSO-E prices, cross-border
flows and generation for the same backcast year, to test Balmorel's supply
side: what it dispatches and trades to meet a given load. Electric heating,
the one validation metric on the demand side, is reported apart, as a
finding about the heat sector.
_Avoid_: Backcast preprocessing

**Cumulative backcast runs**:
A sequence of backcast runs of the same backcast year in which each run keeps
everything the run before it had and adds one step: one or more calibration
inputs or model changes. A step's effect is read against the run before it,
and it depends on the order of the steps, so the steps are not independent
effects. The counterpart of leave-one-out ablation, in which each run removes
one development from a fixed reference run.
_Avoid_: Ablation (that removes from a reference run; it does not add)

**Calibration input**:
A backcast input derived from observed data for the backcast year that says
what was available or given that year (nuclear and thermal outages, the
usable interconnector capacity, the VRE and demand levels, output that ran
regardless of price), not what the model should decide. Results that a
calibration input fixes by construction are not evidence in backcast
validation.
_Avoid_: Tuning, fitting

**Observed Flow Limit**:
The usable capacity of one direction of an interconnector in a backcast: the
99th percentile of the observed hourly flow in that direction, over the
hours of the backcast year with flow in that direction. A direction without
flow gets 0. On a border that spans several ENTSO-E zones, it is taken on
the flows summed hour by hour. A calibration input.
_Avoid_: Observed Max Flow (the earlier definition, which an outlier hour
could set), NTC, transmission capacity

**Nuclear availability**:
The share of a country's nuclear capacity that could run in a given week of
the backcast year, taken from the highest observed hourly nuclear output in
that week. It includes outages and maintenance, and closures: weeks after a
country's observed series ends are rated zero. A calibration input.
_Avoid_: Capacity factor, load factor (those describe output, not
availability)

**Natural-inflow hydro**:
Run-of-river and reservoir hydro fed by natural water inflow. It excludes the
output of pumped storage, which is electricity storage.
_Avoid_: Hydro (ambiguous about pumped storage)

**Hydro inflow fallback**:
For a country whose CorRES inflow fails the plausibility check, or that
CorRES covers only partly or not at all, the inflow level comes from observed
long-term natural-inflow hydro generation instead. CorRES still provides that
year's variation where it has data. A country without CorRES data borrows
the variation of the nearest country that has it, and a week without CorRES
inflow borrows that week from the nearest country, at the borrowing
country's own level. It is a stopgap until CorRES fixes and completes its
inflow series.
_Avoid_: Hydro calibration (the backcast year's generation is never the
reference)

**Reservoir volume**:
The most energy a country's hydro reservoirs can hold, counted as the
electricity their stored water would generate.
_Avoid_: Storage capacity (ambiguous with the turbines' power)

**Level band**:
The lowest and highest level a country's reservoirs may hold at the start of
each week, as shares of the reservoir volume. A band that follows each week's
historical range (a seasonal envelope, as in the Nordics) steers the
reservoir trajectory through the year; a flat band only bounds it.
_Avoid_: HYRSDATA band, storage band

**Reservoir filling**:
The energy stored in a country's hydro reservoirs at the start of each week
of the backcast year, as the country reports it to ENTSO-E. Coverage is the
country's own and may include pumped-storage basins. Its annual extremes
are a calibration input (they set the reservoir volume and, where the
seasonal envelope is missing or borrowed, the level band); its weekly course
is a validation metric.
_Avoid_: Storage profile, filling rate (ENTSO-E's name; it is an energy, not
a share)

**Reservoir trajectory**:
The level of a country's hydro reservoirs at the start of each week of a
backcast run. It is compared against the reservoir filling.
_Avoid_: Storage profile

**Hydro hand-off band**:
How far below the full-year run's reservoir level the rolling run may end a
week: at most two hours of the area's full reservoir output, at a small cost
per MWh. The rolling run carries the shortfall into the next week and ends
the year at the full-year run's level, so its hydro energy over the year is
the full-year run's. It absorbs the difference between the full-year run's
24 sampled hours of a week and the week's 168 (docs/adr/0006).
_Avoid_: Water slack (suggests extra water), hydro slack

**VRE level**:
The annual output a country's wind or solar fleet could deliver in the
backcast year: the weather year's full-load hours, scaled per country and
kind (solar, onshore, offshore) so that it equals ENTSO-E's reported output
for that year. The hourly profile still comes from the weather year. Written
as `WNDFLH`/`SOLEFLH` overrides. A calibration input.
_Avoid_: Capacity factor (that describes output after curtailment)

**Thermal availability**:
The share of a country's fossil, biomass or waste `GKFX` of one fuel group
that could run in a given week of the backcast year: ENTSO-E's installed
capacity as a share of `GKFX` (at most 1), less the capacity ENTSO-E reports
as out of service that week. Taken from ENTSO-E's installed capacity and
outage reports, never from observed output, because the fossil mix is a
validation metric. Written as weekly `GKRATE` overrides to
`GKRATE_THERMAL_ENTSOE.inc`. A calibration input.
_Avoid_: Capacity factor (that describes output); Nuclear availability (that
is taken from observed output)

**Transmission availability**:
The share of one direction's Observed Flow Limit that could be used in a
given week of the backcast year: the mean over the week's hours of the
capacity that ENTSO-E's transmission outage reports leave in service after
planned and forced outages, capped at the Observed Flow Limit, as a share of
that limit. It is rated per week, not per hour, because a weekly outage rate
is something a future scenario could also be given, while the hours of a
specific outage are not. Only directions whose reports describe the whole
border are rated: the largest reported capacity is at least half the
Observed Flow Limit, the border is not flow-based, and observed flow did not
exceed the reported capacity in a fifth or more of the outage hours. Every
other direction is rated 1. The ratings never come from observed flows,
which are a validation metric; flows only decide, once per direction,
whether its reports are credible. Written as weekly `XKRATE` overrides to
`XKRATE_ENTSOE.inc`. A calibration input.
_Avoid_: NTC, offered capacity (a TSO's market allocation, which also cuts
for internal congestion); weekly limit (collides with Observed Flow Limit and
weekly flow cap)

**Weekly flow cap**:
The most electricity one direction of an interconnector may carry in a given
week of the backcast year: the mean observed ENTSO-E flow in that direction
over the week's hours with data, as a share of the Observed Flow Limit, times
the week's hours. Balmorel may move that energy in whichever hours it likes,
within each hour's capacity, but no more over the week; a week without flow
closes the direction for that week. Weeks with data in fewer than half their
hours, and directions without data, are not capped. Written to
`XFLOWCAP_S.inc`, whose existence switches Balmorel's `XFLOWCAP` addon on.
Used as a calibration input, but by exception: it is taken from observed
flows, a validation metric, and a future scenario could not be given it, so
it fixes the ceiling of each direction's weekly flow energy by construction
(pybalmorel ADR 0017).
_Avoid_: Transmission availability (that limits the power in every hour, from
outage reports); weekly energy limit (says nothing of where the cap comes
from)

**Must-run floor**:
The lowest electricity output a zone's fossil, biomass or waste fuel group
kept in a week of the backcast year when it would have paid to stop: the
week's lowest observed hourly output (ENTSO-E), for weeks in which the
zone's day-ahead price stayed at or below 40 €/MWh for at least 4 hours, and
for biomass and waste in every week. Balmorel must produce at least that
much in every time step of the week, or pay a penalty per MWh short. It
fixes only the bottom of the fossil mix by construction; the fossil mix
above the floor stays a validation metric. Written to `MUSTRUN_FLOOR.inc`,
whose existence switches Balmorel's `MUSTRUN` addon on. A calibration input.
_Avoid_: Minimum load (a property of one unit); Must-run (a plant flag, not
an observed level)

**Validation metric**:
A result the model must reproduce on its own to pass backcast validation:
prices, cross-border flows (with the weekly flow cap on, only where they
fall short of the observed weekly energy, and their shape within the week),
the fossil mix above the must-run floor, electric heating (reported apart,
see Backcast validation), and the timing of nuclear and hydro output within
the year, and the reservoir trajectory. Never derived from the same data as
a calibration input, with two exceptions: the weekly flow cap, which is taken
from observed flows, and the reservoir filling, whose annual extremes set
reservoir volumes and level bands (pybalmorel ADR 0018).
_Avoid_: Target (ambiguous between the two)

**Observed load**:
Electricity demand as actually measured, taken from ENTSO-E. It includes
whatever EV charging and power-to-heat happened that year. It sets the
demand level and the netted demand profile, so it is a calibration input at
every level, the system's, each country's and each hour's: a country's gap
between Balmorel's load and observed load is not a supply-side error. With
the iterated demand level and profile it is what the last iteration left, the
change in the country's electric heating and transmission losses since the
previous run, in each hour. In the first run of a backcast year, whose
level leaves out Eurostat's heating, it is the electric-heating error
(Balmorel's electric heating less Eurostat's) plus transmission losses.
_Avoid_: Demand (ambiguous)

**Observed demand profile**:
The hourly shape of a backcast's exogenous electricity demand in the first
run of a backcast year, and after it in the regions the netted demand
profile can't cover: the backcast year's observed load on the backcast
calendar. Balmorel scales it to the demand level, so only its shape is
observed. Observed load already contains the electric heating that Balmorel
adds on top of its exogenous demand, so the heating's seasonal and hourly
variation is counted twice. A calibration input.
_Avoid_: Modelled demand (CorRES's profile, which a backcast does not use);
load profile

**Netted demand profile**:
The hourly shape of a region's exogenous electricity demand in a backcast run
after the first: its observed load in each hour, less what the previous
backcast run added on top of its exogenous demand in that hour (transmission
losses, electric heating, and distribution losses on anything but exogenous
demand), net of distribution losses and floored at zero. It shapes all of
the region's exogenous demand, and its annual total is the demand level: the
two are one series, iterated together, so that Balmorel's load is the
observed load in every hour. Where Balmorel's electric heating is wrong, the
netted profile carries the error (Italy 2023: half as high in winter as in
summer); its winter/summer ratio against the observed load's is part of the
electric-heating finding. A region whose observed load is implausible, or
whose demand level isn't written, keeps its observed demand profile. A
calibration input (pybalmorel ADR 0019).
_Avoid_: Observed demand profile (the raw observed shape); residual load
(load net of wind and solar)

**Modelled demand**:
The exogenous electricity demand profile produced by CorRES for a weather year
and used as Balmorel input. It excludes the consumption Balmorel decides
endogenously (power-to-heat, EV charging). A backcast does not use it: its
exogenous demand follows the observed demand profile instead.
_Avoid_: Demand (ambiguous), load

**Demand level**:
The annual exogenous electricity demand (`DE`) of a region in the backcast
year: its ENTSO-E load over the backcast calendar, extrapolated to the 8760
hours Balmorel spreads `DE` over, less what the previous backcast run added
on top of `DE`: its transmission losses, the electricity it used for heat
(`ENDOGENOUS_ELECT2HEAT`), and its distribution losses on anything but
exogenous demand (on that heating, and on wind and solar output); all net
of Balmorel's distribution losses. Its electric heating and losses respond to
the level, so the level is iterated over runs for as long as the user finds
the previous run's residual worth closing. The first run of a new backcast
year has no previous run and leaves out the electricity Eurostat reports for
heating instead (household space and water heating, electric boilers and
heat pumps in district heating). Taken from ENTSO-E's load rather than
Eurostat's final consumption because the two differ in coverage (DE: ENTSO-E
sees 7% less). With the previous run's heating, it is the annual total of the
netted demand profile. Written as `DE` overrides to `DE_ENTSOE.inc`, which the
backcast applies again after the INDUSTRY and INDIVUSERS addons have
adjusted `DE`. A calibration input; electric heating, Balmorel's against
Eurostat's, stays a validation metric.
_Avoid_: Final consumption (Eurostat's figure, with different coverage);
Demand (ambiguous)

**Historical price series**:
An observed market price for a fuel or emission allowance over the backcast
year, at daily resolution, mapped onto the backcast calendar.

**Price year**:
The euro year that every monetary input to Balmorel is expressed in: €2016.
Historical prices are deflated to it before they are used as inputs.
_Avoid_: Base year, EUR2012 (outdated header leftover)

**CO2 tax**:
The cost per tonne of CO2 emitted, as Balmorel models it. In a backcast it is
set from the EUA price.
_Avoid_: CO2 price (ambiguous between the model input and the market price)

**EUA price**:
The observed market price of an EU emission allowance. It is the source data
for the CO2 tax in a backcast.
_Avoid_: CO2 tax (that is the model input)
