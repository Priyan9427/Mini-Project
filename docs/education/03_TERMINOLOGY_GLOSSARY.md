# OceanX — Terminology Glossary

Each entry gives a beginner explanation and a research-oriented meaning. Implementation status is stated only where current project governance provides it; otherwise it is marked for implementation verification.

| Term | Plain-language meaning | Research meaning / caution |
|---|---|---|
| Ocean observation | A measurement about the ocean. | A recorded observation from an instrument or observing system. |
| ARGO float | A drifting instrument that measures ocean conditions, including below the surface. | Profiling float observing temperature/salinity and other variables according to its configuration. Actual ingestion must be verified. |
| Satellite observation | A measurement made remotely from space. | Often provides broad surface-related observations; does not automatically provide subsurface profiles. |
| Marine sensor | An instrument that measures ocean conditions at a location or platform. | Characteristics depend on sensor type, deployment and sampling regime. |
| Historical dataset | Previously collected measurements. | Archived observations with their own temporal, spatial and provenance characteristics. |
| Multisource evidence | Information from more than one observing source. | Heterogeneous evidence whose compatibility and provenance must be established. Catalog presence is not ingestion. |
| Study domain | The part of the ocean the investigation focuses on. | Geographic and/or temporal scope of the research question. |
| Spatial coverage | Where measurements are available. | Geographic distribution and extent of observations. |
| Temporal coverage | Which dates or periods measurements cover. | Time span and sampling frequency of observations. |
| Depth | How far below the ocean surface a measurement was taken. | Vertical coordinate or depth interval; surface-only evidence cannot establish depth stability. |
| Resolution | How finely an area or time period is divided. | Spatial/temporal granularity of observations or derived fields. |
| Sampling density | How many observations are available in an area or period. | Observation count or spatial/temporal sampling intensity. |
| Representation | The way the observations are arranged for analysis. | A defined transformation, aggregation, selection or encoding of evidence. |
| Evidence configuration | One specified setup for preparing evidence. | Representation plus composition choices for an analysis. |
| Composition | Which observations or sources are included. | Selection of data records or source subsets. Current source-composition capability is `PARTIALLY_IMPLEMENTED`: independence checks, feasibility assessments, and API routes operate, but no end-to-end comparison runs — archive sources are insufficient or non-independent; cross-sensor trend/TOST/stability inference is unsupported. |
| Baseline | The reference result used for comparison. | Finding generated from a designated reference configuration; not automatically truth. |
| Alternative representation | Another defensible way to arrange the evidence. | A controlled configuration differing along a specified dimension. |
| Spatial scale | The size of geographic areas used for grouping. | Spatial aggregation/resolution choice. |
| Temporal window | The period of time included in an analysis. | Defined temporal subset or interval. Current support is fully executable within limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days. Other windows are refused. |
| Temporal aggregation | How observations are grouped over time. | Daily, weekly, monthly or other time aggregation where supported. |
| Spatial aggregation | Combining nearby observations into geographic groups. | Spatial gridding/binning or aggregation operation. |
| Depth representation | How measurements are selected or grouped by depth. | Vertical range/level configuration. Genuine ARGO/RAMA ingestion, QC, pressure→depth conversion, explicit vertical bins and descriptive depth slices execute; cross-depth stability inference is unsupported, and OISST subsurface values are never fabricated. |
| Observation subset | A selected portion of the available measurements. | A defined subset used in a repeated analysis. |
| Source removal | Repeating an analysis after excluding a source. | A data-denial/source-dependence test; not currently to be claimed as empirically demonstrated without evidence. |
| Repeated analysis | Running the same analysis again with another evidence setup. | Re-execution under controlled representation changes. |
| Stability | The finding remains sufficiently consistent across tested alternatives. | Consistency under the predefined comparison criteria and tested configuration space only. |
| Instability | The finding changes materially under a tested alternative. | Representation sensitivity under the comparison criteria; not necessarily measurement error. |
| Inconclusive | There is not enough evidence to decide. | A conclusion category that must not be interpreted as stable or unstable. |
| Unsupported | The system cannot perform that test. | Capability limitation, distinct from a scientific conclusion. |
| Directional reversal | The direction of a relationship changes. | Sign/direction change relative to the reference finding. |
| Effect attenuation | The observed relationship becomes weaker. | Reduction in effect magnitude under the defined comparison. |
| Equivalence margin | The largest difference considered practically small for a specified comparison. | Predefined practical-equivalence threshold; not a value learned from the result. OceanX's `±0.010 °C/yr` is exploratory: no source justifies it (SDR-011). Confirm the exact configured parameter and units in the application. |
| Statistical significance | A result meets a specified statistical decision rule. | Depends on the test, assumptions and alpha level; does not by itself measure practical importance. |
| Bootstrap | Repeatedly resampling observed data to study uncertainty. | Resampling-based inference; exact procedure must be read from implementation. |
| Bootstrap replications | How many resampling repeats are performed. | Number of bootstrap resamples. |
| Random seed | A value used to make pseudo-random operations repeatable. | Initializes a pseudorandom generator; same seed alone does not guarantee identical output if other inputs differ. |
| PCG64 | A particular algorithm for generating pseudo-random numbers. | NumPy bit generator; project configuration reports PCG64 and seed 42. |
| Sampling without replacement | Once selected, an item cannot be selected again in that sample. | Sampling design with unique selected indices per draw. |
| Attribution | Identifying which changed dimension is associated with a result change. | Mapping observed instability to one or more varied configuration dimensions; not automatically causal proof. |
| Stability profile | A structured summary of results across tested dimensions. | Multidimensional representation-stability output, limited to supported and executed tests. |
| Replay | Inspecting how a result was produced. | Trace through evidence, transformations, configuration, analysis and comparison. |
| Provenance | Where evidence came from and how it was processed. | Data lineage, source identity, transformations and processing history. |
| Execution capability | What the current system can actually run. | Backend-supported operation, not merely a visible configuration option. |
| Schema-only | The database can describe/store a concept, but execution is not implemented. | Persistence/schema support without an executable analysis pathway. |
| Partial capability | Some but not all of the intended operation is executable. | Incomplete support; exact supported behavior must be disclosed. |
| Experiment | A run of a configured analysis. | Persisted execution with inputs, outputs and status. |
| Investigation | A broader research context organizing evidence and analyses. | Controlled research unit; distinguish from an individual execution. |
| Reference guide | General explanatory information. | Documentation or reference content, not a live result for the selected investigation. |
| Live result | An output from the selected execution/investigation. | Persisted or computed result tied to actual execution context. |
| RSI | OceanX's reported stability-related index. | Interpret only with its source and definition; the reported provisional RSI is `0.5995581764290283` (SDR-010); do not conflate it with persisted or recomputed variants. `0.5959143907173985` is withdrawn. |

## Project-specific capability status
- Five of seven representation dimensions: fully executable.
- Temporal window: fully executable within limits (daily cadence only, more than one calendar month, and a span of at least 365.25 days).
- Depth regime: partial (descriptive ingestion/QC/binning executes; cross-depth inference unsupported).
- Source composition: partially implemented (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs).
- Scientific validation: not established (`SCIENTIFICALLY_VALIDATED = 0`).
- Calibration: `CALIBRATION_NOT_ACCEPTED`.
