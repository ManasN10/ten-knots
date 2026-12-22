# Zones checked against NOAA's official shapes

Written by `python -m tenknots.zones_check`. Official polygons: `data_ref/sma_official.geojson`, from NOAA
Fisheries (InPort item 70994). Ship positions: 2025-10-01 to 2025-10-31, ships 20 m and longer, one per ship-minute, moving at 1 knot or more.

The SQL keeps a zone as a 20-mile disc cut by one straight line. The official shapes also follow the
coast, so the straight-line zone always covers some land, which is why its area is larger. Land doesn't
matter to ships, so the useful numbers are the water it misses and the moving ships it wrongly adds.

| Port | Official area (sq nm) | Straight-line area (sq nm) | Official water missed | Moving positions missed | Moving positions added | Within 3%? |
|---|---|---|---|---|---|---|
| CHES | 529 | 629 | 0.0% | 0.0% | 3.2% | no, explained below |
| NYNJ | 443 | 629 | 0.0% | 0.0% | 6.3% | no, explained below |
| DELB | 484 | 629 | 0.0% | 0.0% | 8.6% | no, explained below |
| MORE | 653 | 621 | 8.5% | 1.8% | 0.1% | no, explained below |

## Differences

- **CHES.** Extra positions are in inlets and sheltered water behind the Virginia Beach shore, south of Cape Henry.
- **NYNJ.** Extra positions are in Sandy Hook Bay, the Shrewsbury River and the channels behind the Rockaways.
- **DELB.** Extra positions are in Cape May Harbor and canal, and Lewes harbor. The legal line has a second segment from Harbor of Refuge Light to Cape Henlopen, which one straight line can't follow.
- **MORE.** The coast turns north at Cape Lookout, so no single line through Beaufort Inlet keeps the water to its northeast. The chosen line (5 degrees north of east) misses the least traffic of any angle tried.

For CHES, NYNJ and DELB the straight line misses no official water. Every added position is in sheltered
water behind the shore, reached through small inlets that cargo ships can't use. Ships there could still
start a crossing, so gate 1 also reports the share of complete cargo crossings that leave the official
zone.

Maps: [CHES](img/zones_CHES.png), [NYNJ](img/zones_NYNJ.png), [DELB](img/zones_DELB.png), [MORE](img/zones_MORE.png)
