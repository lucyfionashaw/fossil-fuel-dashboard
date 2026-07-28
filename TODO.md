# Dashboard Edit Notes

Add your edit requests here. Claude will read this file at the start of each session.
Format: just write whatever you want — bullet points, paragraphs, whatever works.

## Pending Edits

### Political Donations
- [ ] Consider Canada data (Elections Canada, more limited)

## Completed
- [x] New "Who Owns Coal?" tab (ownership.html): 2x2 mekko of state/private x domestic/foreign ownership for coal mines vs power plants, world/region/country filter. GEM Global Energy Ownership Tracker (May 2026) + GCPT/GCMT host-country joins; pipeline in tools/build_ownership_data.py
- [x] Major restructure: 12 → 10 sections, narrative arc (Scale → Cost → Persistence → Transition)
- [x] Merged Coal Tax + Revenue → revenue.html ("Revenue & Tax")
- [x] Merged FX Revenue + Import Exposure → trade.html ("Trade & Security")
- [x] Chart.js global defaults (chart-defaults.js) added to all pages
- [x] CSS modernisation: segmented toggle buttons, tab transitions, nav scroll indicators, responsive typography
- [x] Within-page navigation (jump-to) on 8 long pages
- [x] Fixed confusing charts: context area→line, phaseout stock split into 2, donations ROI standardised to 80:1
- [x] Removed duplicate visualisations (investment doughnut, revenue fiscal dependency bars)
- [x] Sub-national data: US state coal employment (jobs), US state political contributions (donations), India CIL subsidiaries + state royalties (revenue)
- [x] Jobs: "Just Transition Question" section with transition cost analysis
- [x] Investment: divestment policies section + BRI callout
- [x] Landing page rewritten with 4-act narrative structure
- [x] Graveyard: archived Marimekko charts, fiscal dep bars, country cards, old page references
- [x] Fixed colors.js: removed duplicate Bangladesh, changed Peru to avoid China collision
- [x] Collapsible sections for heavy detail (tax types, country tax blocks, US state data)
- [x] Consistent color scheme across all pages
- [x] Cover/landing page instead of Task 1 as homepage
- [x] Rename "tasks" to "sections"
- [x] Energy Context: CO2 intensity per kWh, tonnes coal per MWh by country
- [x] Subsidies: job-saving cost case studies (JH Campbell, Poland, Germany, SA, Australia)
- [x] Electricity: existing coal vs new renewables analysis
- [x] Build all 12 section pages
- [x] Coal Tax: complete rewrite with verified data, clickable URLs, REPORTED/CALC tags
- [x] Republican color fix (#d6604d → #cc0000)
- [x] Jobs: remove fabricated power generation data, share-by-commodity chart, dev/developing trends
- [x] Jobs: flip labor intensity to productivity (tonnes per worker)
- [x] Graveyard tab: created page, moved Energy Security Risk Index + Import Dependency Trends from imports.html
- [x] Import Exposure: country toggle chart, energy demand growth, Marimekko (volume vs dependency)
- [x] Data Audit: fx.html + revenue.html verified and corrected
- [x] Data Audit: clickable source URLs across all 12 tabs
- [x] Coal Phaseout: full rebuild with GEM methodology (6 regions, additions/retirements/stock, gen TWh overlay)
- [x] Political Donations: Australia (AEC/Market Forces/Climate Integrity) + UK (DeSmog/Electoral Commission) data
