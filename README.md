# Frontier Park Finder

A free finder for every National Park Service site and every Texas state park. It shows campsites, RV hookups, cabins, lodges, seasons, fees and activities, all taken from official sources. Made by [290 Frontier Company](https://www.etsy.com/shop/290frontierco) · [Homesteading for Beginners on YouTube](https://www.youtube.com/@TXHomesteadingforBeginners).

It's a static site (GitHub Pages). All park data is in `data/parks.json`, built from:
- the NPS Data API (developer.nps.gov): parks, campgrounds, amenities, places
- Texas Parks and Wildlife public park pages (tpwd.texas.gov/state-parks)

`scripts/` holds the build tools: `fetch_tpwd.py` and `build_data.py`. They expect a working folder with `raw/` caches and write to `site/data/parks.json`. Copy the output to `data/` here.
If a value isn't in an official source, the site shows it as Unknown. Not affiliated with NPS or TPWD.
