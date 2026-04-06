# Lead Analyzer — Metric Definitions & Analysis Brain

## Data Sources
- **Leads**: `/v1/people?source=Property Insider Pro&fields=allFields`
- **Events**: `/v1/events?personId={id}` — interaction history
- **Deals**: `/v1/deals` — revenue data

## Stage Mapping (FUB defaults — adjust if your pipeline differs)
| Stage | Meaning |
|-------|---------|
| New | Just entered system |
| Attempted | Outreach attempted, no response |
| Active | Engaged / in conversation |
| Appointment Set | Appointment scheduled |
| Met | Appointment completed |
| Under Contract | Deal in progress |
| Closed | Transaction closed |
| Past Client | Closed + completed |
| Inactive | Cold / no activity |
| Trash | Removed from pipeline |

## Metric Definitions

### 1. Total Leads by Month
- **Formula**: Count of leads grouped by `created` date, bucketed by calendar month
- **Output**: Table — Month | Lead Count | % Change from Prior Month

### 2. Lead-to-Appointment Conversion
- **Formula**: Leads that reached "Appointment Set" or "Met" ÷ total leads × 100
- **Flag**: Anything below 10% is worth investigating
- **Per agent**: Same formula filtered by `assignedUserId`

### 3. Lead-to-Closing Conversion
- **Formula**: Leads with stage "Closed" or "Past Client" ÷ total leads × 100
- **Industry benchmark**: 2-5% is typical for digital leads
- **Per agent**: Same formula filtered by `assignedUserId`

### 4. Average Response Time
- **Formula**: Time from lead `created` to first outbound event (call, email, text)
  by any agent for that lead
- **Outbound event types**: `call`, `email_sent`, `text_sent`, `note` (with direction outbound)
- **Mean & median**: Both reported — median more reliable when outliers exist
- **Flag**: Any lead where first contact > 24h or no contact ever
- **Per agent**: Breakdown by `assignedUserId`

### 5. Revenue per Lead
- **Formula**: Sum of won deal values ÷ total leads
- **Won deal criteria**: deal `stage` = "Won" or `closeDate` is set with value > 0
- **Per agent**: Sum of that agent's won deals ÷ leads assigned to that agent

### 6. Lead Quality Score (1–10)
Composite score per lead. Points awarded:

| Criteria | Points |
|----------|--------|
| Has email address | +1 |
| Has phone number | +1 |
| Has property address or price range | +1 |
| Has responded (inbound event exists) | +2 |
| Stage is "Active" or better | +1 |
| Stage is "Appointment Set" or better | +2 |
| Last activity within 30 days | +1 |
| Deal attached (even if open) | +1 |

**Score interpretation**: 1-3 = Low, 4-6 = Medium, 7-10 = High

### 7. Stale Leads
- **Definition**: No activity (event of any type) in 30+ days AND stage is not
  "Closed", "Past Client", "Inactive", or "Trash"
- **Output**: Ranked list — Name | Assigned Agent | Days Since Last Activity | Stage | Phone
- **Threshold options**: 30 days (default), 60 days (neglected), 90 days (zombie)

### 8. Agent Performance
Per-agent breakdown of ALL metrics above:
- Total leads assigned
- Leads created this month vs prior month
- Appointment conversion rate
- Closing conversion rate
- Median response time
- Revenue generated
- Average lead quality score
- Stale lead count
- **Rank agents** by conversion rate and response time

### 9. Cost per Lead / ROI
*(Enabled only when `MONTHLY_SPEND` is set in .env)*
- **Cost per lead**: Monthly spend ÷ leads created that month
- **Cost per appointment**: Monthly spend ÷ appointments set
- **Cost per closing**: Monthly spend ÷ closings
- **ROI**: (Total deal revenue - Total spend) ÷ Total spend × 100

### 10. Speed to Lead by Day of Week
- **Formula**: For each lead, find first outbound contact. Bucket by day of week of
  lead creation. Calculate median response time per bucket.
- **Output**: Mon–Sun heatmap showing fastest/slowest response days
- **Insight trigger**: If weekend leads respond 2x slower, flag it

## Analysis Principles
1. **Always compare to last run** — flag improvements and regressions
2. **Highlight outliers** — top performer and bottom performer per metric
3. **Surface actionable items** — don't just report numbers, say what to do
4. **Respect privacy** — never log API keys or personal data to shared files
5. **Flag data quality issues** — missing stages, leads with no events, etc.

## Report Structure
```
# Lead Intelligence Report — [Date]
## Executive Summary (3-4 bullets)
## Metrics
  - Total Leads by Month
  - Conversion Funnel
  - Response Time Analysis
  - Revenue per Lead
  - Lead Quality Distribution
  - Stale Lead Watch List
  - Agent Performance Table
  - Speed to Lead by Day of Week
## Watch List (changes from last run)
## Action Items (concrete next steps)
## Comparison to Last Run
```
