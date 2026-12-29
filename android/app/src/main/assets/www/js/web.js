// Internet ohne Schlüssel: Suche (DuckDuckGo, Wikipedia), Wetter (Open-Meteo), News (Google News).
import { http } from "./native.js";
import { lang } from "./i18n.js";

const decode = s => String(s || "")
  .replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'")
  .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&nbsp;/g, " ").replace(/\s+/g, " ").trim();

export async function search(query, max = 5) {
  const out = [];
  try {
    const r = await http("https://html.duckduckgo.com/html/", {
      method: "POST", timeout: 15000,
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "q=" + encodeURIComponent(query) + "&kl=" + (lang() === "de" ? "ch-de" : "us-en"),
    });
    const re = /<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>[\s\S]*?class="result__snippet"[^>]*>([\s\S]*?)<\/(?:a|div)>/g;
    let m;
    while ((m = re.exec(r.body)) && out.length < max) {
      let url = m[1];
      const u = url.match(/uddg=([^&]+)/);
      if (u) url = decodeURIComponent(u[1]);
      if (url.startsWith("//")) url = "https:" + url;
      out.push({ title: decode(m[2]), url, snippet: decode(m[3]) });
    }
  } catch {}
  if (out.length < 2) {
    try {
      const w = await http(`https://${lang()}.wikipedia.org/w/rest.php/v1/search/page?q=${encodeURIComponent(query)}&limit=3`, { timeout: 12000 });
      for (const p of w.json()?.pages || []) out.push({ title: p.title, url: `https://${lang()}.wikipedia.org/wiki/${encodeURIComponent(p.key)}`, snippet: decode(p.excerpt) });
    } catch {}
  }
  return out;
}

export async function readPage(url, max = 7000) {
  if (!/^https:\/\//.test(url)) throw new Error("nur https");
  const r = await http(url, { timeout: 20000, headers: { Accept: "text/html,*/*" } });
  let html = r.body.replace(/<(script|style|noscript|svg|nav|footer|header)[\s\S]*?<\/\1>/gi, " ");
  const title = decode((html.match(/<title[^>]*>([\s\S]*?)<\/title>/i) || [])[1]);
  const text = decode(html.replace(/<\/(p|div|h\d|li|br|tr)>/gi, "\n"));
  return { title, text: text.slice(0, max) };
}

// ------------------------------------------------------------------ Wetter
const CODES = {
  0: ["klar", "clear"], 1: ["meist klar", "mostly clear"], 2: ["teils bewölkt", "partly cloudy"], 3: ["bedeckt", "overcast"],
  45: ["Nebel", "fog"], 48: ["Reifnebel", "freezing fog"], 51: ["leichter Niesel", "light drizzle"], 53: ["Niesel", "drizzle"],
  55: ["starker Niesel", "heavy drizzle"], 61: ["leichter Regen", "light rain"], 63: ["Regen", "rain"], 65: ["starker Regen", "heavy rain"],
  66: ["gefrierender Regen", "freezing rain"], 67: ["gefrierender Regen", "freezing rain"], 71: ["leichter Schneefall", "light snow"],
  73: ["Schneefall", "snow"], 75: ["starker Schneefall", "heavy snow"], 77: ["Schneegriesel", "snow grains"],
  80: ["Regenschauer", "rain showers"], 81: ["Regenschauer", "rain showers"], 82: ["heftige Schauer", "violent showers"],
  85: ["Schneeschauer", "snow showers"], 86: ["Schneeschauer", "snow showers"], 95: ["Gewitter", "thunderstorm"],
  96: ["Gewitter mit Hagel", "thunderstorm with hail"], 99: ["Gewitter mit Hagel", "thunderstorm with hail"],
};
export const describeCode = c => (CODES[c] || ["–", "–"])[lang() === "de" ? 0 : 1];

export async function weather(city, days = 3) {
  const g = await http(`https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(city)}&count=1&language=${lang()}`, { timeout: 12000 });
  const place = g.json()?.results?.[0];
  if (!place) return null;
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${place.latitude}&longitude=${place.longitude}` +
    "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m" +
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset" +
    `&timezone=auto&forecast_days=${Math.min(7, Math.max(1, days))}`;
  const w = (await http(url, { timeout: 12000 })).json();
  return {
    city: place.name, country: place.country,
    now: { temp: Math.round(w.current.temperature_2m), feels: Math.round(w.current.apparent_temperature), code: w.current.weather_code,
           desc: describeCode(w.current.weather_code), wind: Math.round(w.current.wind_speed_10m), humidity: w.current.relative_humidity_2m },
    days: w.daily.time.map((d, i) => ({ date: d, code: w.daily.weather_code[i], desc: describeCode(w.daily.weather_code[i]),
      max: Math.round(w.daily.temperature_2m_max[i]), min: Math.round(w.daily.temperature_2m_min[i]), rain: w.daily.precipitation_probability_max[i] ?? 0 })),
  };
}

// ------------------------------------------------------------------ News
export async function news(topic = "", max = 6) {
  const de = lang() === "de";
  const loc = de ? "hl=de&gl=CH&ceid=CH:de" : "hl=en-US&gl=US&ceid=US:en";
  const url = topic ? `https://news.google.com/rss/search?q=${encodeURIComponent(topic)}&${loc}` : `https://news.google.com/rss?${loc}`;
  const r = await http(url, { timeout: 15000 });
  const items = [];
  const re = /<item>[\s\S]*?<title>([\s\S]*?)<\/title>[\s\S]*?<link>([\s\S]*?)<\/link>[\s\S]*?<pubDate>([\s\S]*?)<\/pubDate>/g;
  let m;
  while ((m = re.exec(r.body)) && items.length < max) {
    items.push({ title: decode(m[1].replace(/<!\[CDATA\[|\]\]>/g, "")), url: decode(m[2]), date: m[3] });
  }
  return items;
}
