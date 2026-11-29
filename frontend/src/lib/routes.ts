/**
 * Plain-English explainers for the visa routes and labels the registers use, and the official
 * sources behind them. Summaries only: the official source is always the reference.
 */

export type Country = "GB" | "NL" | "DK" | "US";

export const SOURCES: { country: Country; name: string; publisher: string; url: string; cadence: string }[] = [
  {
    country: "GB",
    name: "Register of licensed sponsors: workers",
    publisher: "UK Home Office",
    url: "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers",
    cadence: "checked daily",
  },
  {
    country: "NL",
    name: "Public register of recognised sponsors",
    publisher: "IND (Immigration and Naturalisation Service)",
    url: "https://ind.nl/en/public-register-recognised-sponsors",
    cadence: "checked daily",
  },
  {
    country: "DK",
    name: "Companies certified for the Fast-track scheme",
    publisher: "SIRI (Danish Agency for International Recruitment and Integration)",
    url: "https://www.nyidanmark.dk/en-GB/Words-and-concepts/SIRI/Certified-companies",
    cadence: "checked daily",
  },
  {
    country: "US",
    name: "H-1B Employer Data Hub",
    publisher: "USCIS",
    url: "https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub",
    cadence: "fiscal years 2019 onwards",
  },
];

type RouteInfo = { country: Country; text: string };

export const ROUTES: Record<string, RouteInfo> = {
  "Skilled Worker": {
    country: "GB",
    text: "The main UK work visa: a job with a licensed sponsor at the required skill and salary level.",
  },
  "Global Business Mobility: Senior or Specialist Worker": {
    country: "GB",
    text: "Staff of an overseas company moving temporarily to its UK branch. Replaced the old intra-company transfer route.",
  },
  "Global Business Mobility: Graduate Trainee": {
    country: "GB",
    text: "Graduates of an overseas company moving to its UK branch as part of a training programme.",
  },
  "Global Business Mobility: UK Expansion Worker": {
    country: "GB",
    text: "Senior staff sent to set up the UK branch of an overseas company that isn't trading in the UK yet.",
  },
  "Global Business Mobility: Service Supplier": {
    country: "GB",
    text: "Staff of an overseas company delivering a service to a UK client under a UK trade agreement.",
  },
  "Global Business Mobility: Secondment Worker": {
    country: "GB",
    text: "Staff of an overseas company seconded to a UK business under a high-value contract.",
  },
  "Scale-up": {
    country: "GB",
    text: "A job with a fast-growing UK business that the Home Office recognises as a scale-up.",
  },
  "Creative Worker": {
    country: "GB",
    text: "Short-term work in the creative industries, such as performers, artists and film crew.",
  },
  "International Sportsperson": {
    country: "GB",
    text: "Elite sportspeople and qualified coaches.",
  },
  "Charity Worker": {
    country: "GB",
    text: "Unpaid voluntary work for a charity, for up to a year.",
  },
  "Tier 2 Ministers of Religion": {
    country: "GB",
    text: "Religious leaders, such as ministers, taking up a post in a UK faith community.",
  },
  "Religious Worker": {
    country: "GB",
    text: "Temporary religious work outside a pastoral role, for example in a religious order.",
  },
  "Government Authorised Exchange": {
    country: "GB",
    text: "Work experience, training, research or fellowships through an approved exchange scheme.",
  },
  "International Agreement": {
    country: "GB",
    text: "Work covered by international law, for example for a foreign government or an international organisation.",
  },
  "Seasonal Worker": {
    country: "GB",
    text: "Seasonal horticulture or poultry work, for up to six months.",
  },
  "Tier 2 General": {
    country: "GB",
    text: "The old name for the Skilled Worker route, still shown on a few register entries.",
  },
  "Intra-company Routes": {
    country: "GB",
    text: "Older intra-company transfer routes, now replaced by Global Business Mobility.",
  },
  "Intra Company Transfers (ICT)": {
    country: "GB",
    text: "Older intra-company transfer routes, now replaced by Global Business Mobility.",
  },
  "Recognised sponsor: work": {
    country: "NL",
    text: "Recognised by the IND as a sponsor for work permits. Recognition is required to hire highly skilled migrants.",
  },
  "Recognised sponsor: research": {
    country: "NL",
    text: "Recognised by the IND to bring in researchers under the EU researchers scheme.",
  },
  "Fast-track certified": {
    country: "DK",
    text: "Certified by SIRI for Denmark's Fast-track scheme, which speeds up hiring foreign staff.",
  },
  "H-1B": {
    country: "US",
    text: "The US visa for specialty occupations. Listed when USCIS approved H-1B petitions the company filed.",
  },
};

export const routeInfo = (route: string): RouteInfo | undefined => ROUTES[route];
