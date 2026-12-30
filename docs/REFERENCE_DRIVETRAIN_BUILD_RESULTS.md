# HM290 + NP205 reference build — execution record

The bundled v9.1 CadQuery generator was executed in the supplied environment using CadQuery 2.8.0 / OCP 7.9.3.1.

## Generator results

All 12 interference checks emitted `PASS`:

- HM290 front / rear case
- HM290 front case / bellhousing
- HM290 rear case / shift tower cover
- HM290 rear case / adapter spacer
- Adapter spacer / NP205 case
- NP205 case / PTO cover
- NP205 case / inspection cover
- NP205 case / front retainer
- NP205 case / rear retainer
- Wet-clutch basket / idler cluster
- 12V coil ring / idler cluster
- Crossover linkage / idler cluster

The generator exported:

- `Full_Drivetrain.step` — 7,104,657 bytes
- `NP205_12V_AWD_SubAssembly.step` — 3,775,882 bytes
- `bom_manifest.json` — 105 BOM entries, calculated total mass 169.989 kg
- `awd_bom_manifest.json`

## Full STEP inspection

| Metric | Result |
|---|---:|
| Solid count | 172 |
| Shell count | 172 |
| Face count | 2,056 |
| Edge count | 4,396 |
| Vertex count | Included in B-rep, not reported by the optimizer summary |
| Volume | 39,284,528.265 mm³ |
| Bounding box X | 1,108.950 mm |
| Bounding box Y | 626.436 mm |
| Bounding box Z | 673.780 mm |
| OpenCascade validity | PASS |

GeoParametric3D's existing OCCT importer successfully ingested the master STEP as a display mesh with 74,829 vertices and 234,891 triangle indices.

## Optimizer trial

A conservative v9.1 same-domain OCCT optimization was run on this generated STEP. It preserved all 172 solids, all 2,056 faces, all 4,396 edges, volume and bounding box. No redundant same-domain topology was found to merge. The AP242 serialization was 7,187,076 bytes (1.16% larger than the original serialization). This is not a failed geometry result; it is evidence that this already-clean CadQuery STEP did not offer a topology reduction opportunity.

## Engineering qualification

These are software/build checks, not a production-release certification. Passing the listed pairwise interference checks does not establish OEM interchangeability, gear contact pattern, gear strength, bearing fits, thread engagement, sealing, lubrication, heat treatment, fatigue life, manufacturability or roadworthiness. The HM290 drain/fill plug details and all dimensions remain subject to review and future revision against authoritative drawings and measurements.
