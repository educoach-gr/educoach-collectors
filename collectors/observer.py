"""The observer of educoach-data-pipeline: scholarships, events for pupils, national acts, read by another team's job.

That job (Cloud Run, owned by the data team) reads ~1,760 department and master's sites, 104 scholarship sources
(ΙΚΥ, foundations, careers offices, the bequests of the decentralised administrations) and the ministry's acts; a model
reads every post into fields (deadline, amount, who can apply, summary). It commits its exports to the main branch of
the private repository educoach-gr/educoach-data-pipeline, under data/exports/. This collector reads those files (a
local folder, OBSERVER_EXPORTS, which the workflow fills with a sparse clone) and posts to the Inbox what our
audiences can use.

Rhythm (owner, 20/12/2026: «ανά μέρα πρέπει να παίρνουμε τις πληροφορίες», a topic may have to go out at once):
every run sends what the observer found in the last days and passes the filters below; the gateway drops what it
already has. The research ranks them every day against the week's number the owner set (1-2 videos, 2-3 posts):
RESEARCH.md «The observer's topics».

What passes (the rest is left out on purpose; --explain says why for each item):
  scholarships   open, at least MIN_DAYS to the deadline, for pupils, undergraduates or master's students; not a
                 university's discount on one of its own master's programmes; not PhD or postdoc calls only; never a
                 bequest (κληροδότημα) nor a call tied to a place of origin, a surname or a parent's profession (owner,
                 20/12/2026: «αυτά αφορούν κυρίως καταγωγές και τέτοια»)
  opendays       upcoming, at least MIN_DAYS away, for pupils (open days, school visits, info days, pupil programmes)
  pms_calls      open master's calls with no tuition fees (rare: 0 of 41 on 20/12/2026)
  highlights     the national acts the observer marks for a post (`post: true`: Πανελλαδικές, ΕΒΕ, military schools,
                 ΙΚΥ…), not one department's own date
  post_ideas     the observer's weekly judge, score 3 (its angle goes into the excerpt; it is a lead, not a card)
  never          student distinctions, the deadlines topic (one department's dates), closed or past items

Refs: an act of Διαύγεια is `diavgeia-<ΑΔΑ>` and a ΦΕΚ `fek-<1|2>-<year>-<n>`, as the diavgeia and fek collectors
write them, so the gateway drops the copy that arrives second. Everything else is `observer-<id>`, the observer's own
id, which is also the platform's: educoach.io/ypotrofies/<id>, /ekdiloseis/<id>, /egkykloi/<id>.
"""
import datetime as dt
import json
import os
import re
from urllib.parse import unquote, urlsplit

from .common import clip, item, log, norm, squeeze

try:
    from zoneinfo import ZoneInfo
    ATHENS = ZoneInfo('Europe/Athens')
except Exception:  # pragma: no cover
    ATHENS = None

SOURCE = 'observer'
MIN_DAYS = 7           # a call or an event closer than this is too late for any post
OVERLAP_DAYS = 2       # each run reads again the last days before its cursor (the observer adds items under a day
                       # after our run; the gateway drops the copies)
FIRST_WINDOW = 7       # first run (no cursor): the last week
NARROW_TAGS = {'specific_surname', 'seafarers_children'}   # who you are, not what you need
SITE = 'https://educoach.io'

LEVELS_OK = {'school', 'undergraduate', 'postgraduate'}
PUPIL_KINDS = {'open_day', 'school_visit', 'pupil_programme'}
LEVEL_GR = {'school': 'μαθητές', 'undergraduate': 'προπτυχιακοί', 'postgraduate': 'μεταπτυχιακοί', 'phd': 'διδακτορικό',
            'postdoc': 'μεταδιδακτορικό'}
PROVIDER_GR = {'bequest': 'κληροδότημα', 'university': 'πανεπιστήμιο', 'foundation': 'ίδρυμα', 'foreign': 'φορέας του εξωτερικού',
               'company': 'εταιρεία', 'state': 'δημόσιος φορέας', 'church': 'εκκλησία', 'other': 'άλλος φορέας'}
GROUP_GR = {'pupils': 'μαθητές', 'students': 'φοιτητές', 'public': 'κοινό'}
EVENT_KIND_GR = {'open_day': 'ημέρα ανοιχτών θυρών', 'school_visit': 'επισκέψεις σχολείων', 'info_event': 'ενημερωτική εκδήλωση',
                 'pupil_programme': 'πρόγραμμα ή διαγωνισμός για μαθητές', 'student_event': 'εκδήλωση για φοιτητές',
                 'conference': 'συνέδριο', 'public_lecture': 'ομιλία', 'culture': 'πολιτιστική εκδήλωση', 'festival': 'φεστιβάλ'}
STUDY_GR = {'greece': 'σπουδές στην Ελλάδα', 'abroad': 'σπουδές στο εξωτερικό', 'both': 'Ελλάδα ή εξωτερικό'}
AREA_CATEGORY = {'admissions': 'admission', 'transfers': 'university', 'student_welfare': 'university', 'institutions': 'university',
                 'postgraduate': 'university', 'studies': 'university', 'registration': 'school', 'school_year': 'school'}
# a highlight is national when the act comes from the state, not from one department's site
NATIONAL_HOSTS = ('gov.gr', 'iky.gr', 'et.gr', 'blob.core.windows.net')


def today_athens():
    now = dt.datetime.now(ATHENS) if ATHENS else dt.datetime.utcnow() + dt.timedelta(hours=2)
    return now.date()


def day(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def gr_date(d):
    return d.strftime('%d/%m/%Y') if d else ''


def ref_of(link, oid):
    """diavgeia-<ΑΔΑ> and fek-<issue>-<year>-<n> like the other collectors; else observer-<id>."""
    u = unquote(link or '')
    m = re.search(r'diavgeia\.gov\.gr/(?:opendata/decisions|doc|decision/view)/([0-9Α-ΩA-Z]{10}-[0-9Α-ΩA-Z]{3})', u)
    if m:
        return 'diavgeia-' + m.group(1)
    m = re.search(r'/fek/0?([12])/(\d{4})/\d{4}0?[12](\d+)\.pdf', u)     # …/fek/02/2026/20260207685.pdf
    if m:
        return f'fek-{m.group(1)}-{m.group(2)}-{int(m.group(3))}'
    return f'observer-{oid}' if oid else ''      # no id (a judge's pick): the gateway keys it on the url


def load(folder, rel):
    path = os.path.join(folder, rel)
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    return d.get('items', []) if isinstance(d, dict) else d


# ---------------------------------------------------------------- what passes

def why_not_scholarship(x, today):
    lv = set(x.get('levels') or [])
    dl = day(x.get('deadline'))
    if x.get('status') == 'closed':
        return 'closed'
    if not dl:
        return 'no deadline'
    if (dl - today).days < MIN_DAYS:
        return f'deadline {dl} too close'
    if not lv & LEVELS_OK:
        return 'PhD/postdoc only' if lv else 'no level'
    if x.get('provider_type') == 'university' and lv <= {'postgraduate', 'phd', 'postdoc'}:
        return "a university's discount on its own master's"
    if x.get('provider_type') == 'bequest':
        return 'a bequest'
    c = x.get('criteria') or {}
    if (c.get('origin') or {}).get('required'):
        return 'tied to a place of origin'
    if set(c.get('tags') or []) & NARROW_TAGS:
        return 'tied to a surname or a parent\'s profession'
    return ''


def why_not_event(x, today):
    ev = day(x.get('event_date') or x.get('date'))
    if x.get('status') == 'past' or (ev and ev < today):
        return 'past'
    if 'pupils' not in (x.get('audience_group') or []) and x.get('kind') not in PUPIL_KINDS:
        return f"not for pupils ({x.get('kind')})"
    if ev and (ev - today).days < MIN_DAYS:
        return f'on {ev}, too close'
    return ''


def why_not_pms(x, today):
    dl = day(x.get('deadline'))
    if not (x.get('fees') or {}).get('tuition_free'):
        return 'tuition fees'
    if not dl or (dl - today).days < MIN_DAYS:
        return 'deadline missing or too close'
    return ''


def why_not_highlight(x, today):
    if not x.get('post'):
        return 'not marked for a post'
    host = urlsplit(x.get('link') or '').hostname or ''
    if not host.endswith(NATIONAL_HOSTS):
        return f"one institution's own item ({host})"
    dl = day(x.get('deadline'))
    if dl and dl < today:
        return 'deadline passed'
    if x.get('status') == 'closed':
        return 'closed'
    return ''


# ---------------------------------------------------------------- excerpts

def amount_text(a):
    a = a or {}
    if a.get('eur_monthly'):
        t = f"{a['eur_monthly']:,.0f} € τον μήνα".replace(',', '.')
        return t + (f" για {a['months']} μήνες" if a.get('months') else '')
    if a.get('eur_total'):
        return f"{a['eur_total']:,.0f} €".replace(',', '.')
    return clip(squeeze(a.get('text') or '').rstrip('.'), 170)


def criteria_text(c):
    c = c or {}
    out = []
    if (c.get('income') or {}).get('required'):
        mx = (c['income'] or {}).get('max_family_eur')
        out.append('εισόδημα' + (f' έως {mx:,.0f} €'.replace(',', '.') if mx else ''))
    if (c.get('origin') or {}).get('required'):
        pl = ', '.join(((c['origin'] or {}).get('places') or (c['origin'] or {}).get('regions') or [])[:3])
        out.append('καταγωγή' + (f' ({pl})' if pl else ''))
    if (c.get('merit') or {}).get('required'):
        g = (c['merit'] or {}).get('min_grade')
        out.append('βαθμός' + (f' από {g}' if g else ''))
    if c.get('age_max'):
        out.append(f"έως {c['age_max']} ετών")
    return ', '.join(out)


def excerpt(head, facts, summary, tail=''):
    """Head and facts first (they decide the ranking), then as much of the summary as fits, then the tail."""
    first = head + '. ' + ' '.join(f for f in facts if f)
    room = 600 - len(first) - len(tail) - 4
    body = clip(summary, room) if room > 40 else ''
    return clip(' '.join(p for p in (first, body, tail) if p))


def left(d, today, verb):
    """«κλείνει 31/03/2027, σε 101 μέρες»: the days left decide what can still be made (a video needs two weeks)."""
    return f'{verb} {gr_date(d)}, σε {(d - today).days} μέρες' if d else ''


def scholarship_item(x, today, angle='', also=()):
    dl = day(x.get('deadline'))
    lv = [LEVEL_GR[l] for l in (x.get('levels') or []) if l in LEVEL_GR]
    who = ', '.join(lv) + ('· ' + STUDY_GR[x['study_in']] if x.get('study_in') in STUDY_GR else '')
    money, crit = amount_text(x.get('amount')), criteria_text(x.get('criteria'))
    facts = [f'Ποσό: {money}.' if money else 'Ποσό: δεν το έδωσε ο observer.',
             f'Θέσεις: {x["places"]}.' if x.get('places') else '',
             f'Για: {who}.' if who else '',
             f'Φορέας: {x.get("provider") or "?"} ({PROVIDER_GR.get(x.get("provider_type"), "?")}).',
             f'Κριτήρια: {crit}.' if crit else '',
             f'Ο ίδιος φορέας προκήρυξε και: {"; ".join(clip(t, 80) for t in also)}.' if also else '']
    tail = f'Στην πλατφόρμα: {SITE}/ypotrofies/{x["id"]}' + (f' · Γωνία του observer: {angle}' if angle else '')
    head = f'Observer · υποτροφία ({left(dl, today, "κλείνει")})'
    # the export carries no summary for scholarships, only the page's raw text: the plain «other conditions» instead
    other = ((x.get('criteria') or {}).get('other') or '')
    return item(SOURCE, x['title'], x['link'], x.get('published') or x.get('first_seen') or '',
                excerpt(head, facts, other, tail), 'opportunities', ref_of(x['link'], x['id']))


def event_item(x, today, angle=''):
    ev = day(x.get('event_date') or x.get('date'))
    end = day(x.get('end_date'))
    facts = [f'Έως {gr_date(end)}.' if end and end != ev else '' if ev else 'Χωρίς ημερομηνία ακόμη.',
             f'Πού: {x["location"]}.' if x.get('location') else '',
             'Διαδικτυακά.' if x.get('mode') == 'online' else '',
             f'Για: {", ".join(GROUP_GR.get(g, g) for g in (x.get("audience_group") or []))}.',
             f'Είδος: {EVENT_KIND_GR.get(x.get("kind"), x.get("kind"))}.']
    tail = f'Στην πλατφόρμα: {SITE}/ekdiloseis/{x["id"]}' + (f' · Γωνία του observer: {angle}' if angle else '')
    cat = 'opportunities' if x.get('kind') == 'pupil_programme' else 'admission'
    head = f'Observer · εκδήλωση για μαθητές' + (f' ({left(ev, today, "στις")})' if ev else '')
    return item(SOURCE, x.get('event_title') or x['title'], x['link'], x.get('published') or x.get('first_seen') or '',
                excerpt(head, facts, x.get('summary') or '', tail), cat, ref_of(x['link'], x['id']))


def pms_item(x, today, angle=''):
    dl = day(x.get('deadline'))
    facts = ['Χωρίς δίδακτρα.', f'Τμήμα: {x.get("department") or "?"}.']
    head = f'Observer · μεταπτυχιακό χωρίς δίδακτρα ({left(dl, today, "κλείνει")})'
    return item(SOURCE, x['title'], x['link'], x.get('published') or x.get('first_seen') or '',
                excerpt(head, facts, x.get('summary') or '', f'Γωνία του observer: {angle}' if angle else ''), 'university',
                ref_of(x['link'], x['id']))


def act_item(x, today, angle='', judged=None, plain=None):
    """A national act (an alert of the observer) or a pick of its judge. `plain`: the same act in school_acts.json,
    whose title is in plain words («Αλλαγή στη διαπίστωση σοβαρών παθήσεων…» for a ΦΕΚ heading)."""
    plain = plain or {}
    dl = day(x.get('deadline'))
    facts = [f'Θέμα: {x["alert"]}.' if x.get('alert') else '',
             f'Κρίση του observer: {judged}/3.' if judged else '',
             f'Επίσημος τίτλος: {clip(x["title"], 160)}.' if plain.get('title') else '']
    tail = (f'Στην πλατφόρμα: {SITE}/egkykloi/{x["id"]}' if x.get('kind') in ('circular', 'fek') and x.get('id') else '')
    tail = ' · '.join(t for t in (tail, f'Γωνία του observer: {angle}' if angle else '') if t)
    what = 'σημαντική πράξη' if x.get('alert') else 'πρόταση για post'
    head = f'Observer · {what}' + (f' ({left(dl, today, "κλείνει")})' if dl else '')
    return item(SOURCE, plain.get('title') or x['title'], x['link'], x.get('published') or x.get('first_seen') or x.get('judged') or '',
                excerpt(head, facts, x.get('summary') or plain.get('summary') or '', tail), AREA_CATEGORY.get(x.get('area') or plain.get('area'), ''),
                ref_of(x['link'], x.get('id') or ''))


# ---------------------------------------------------------------- the same call twice, Greek dates

STOP = {'υποτροφιεσ', 'υποτροφια', 'για', 'και', 'των', 'του', 'της', 'στο', 'στη', 'στην', 'απο', 'με', 'σε'}


def words(title):
    return {w for w in re.findall(r'[a-zα-ω]{2,}', norm(title)) if w not in STOP}


def same_call(a, b):
    """Two exports of one call (the foundation's page and the ministry's circular): the same deadline and a title
    that shares most of its distinctive words («IE Foundation», «Ελληνοβρετανικής Συνεργασίας»)."""
    if not a.get('deadline') or a.get('deadline') != b.get('deadline'):
        return False
    wa, wb = words(a.get('title')), words(b.get('title'))
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.4


MONTHS = {'ιανουαρι': 1, 'φεβρουαρι': 2, 'μαρτι': 3, 'απριλι': 4, 'μαι': 5, 'ιουνι': 6, 'ιουλι': 7, 'αυγουστ': 8,
          'σεπτεμβρι': 9, 'οκτωβρι': 10, 'νοεμβρι': 11, 'δεκεμβρι': 12}


def last_date(text, year):
    """The latest date a Greek text names («έως 18 Δεκεμβρίου», «4 Ιανουαρίου 2027», «29/01/2027»), or None."""
    t, out = norm(text), []
    for d, m, y in re.findall(r'\b(\d{1,2})\s+([α-ω]+)(?:\s+(\d{4}))?', t):
        mo = next((v for k, v in MONTHS.items() if m.startswith(k)), None)
        if mo:
            try:
                out.append(dt.date(int(y) if y else year, mo, int(d)))
            except ValueError:
                pass
    for d, m, y in re.findall(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', t):
        try:
            out.append(dt.date(int(y), int(m), int(d)))
        except ValueError:
            pass
    return max(out) if out else None


# ---------------------------------------------------------------- the run

def select(folder, today, since, explain=False):
    """Everything that passes and was first seen on or after `since`. Returns (items, newest first_seen day)."""
    newest, links = since, set()
    kept = []                                   # (topic, raw, make)

    ideas = {p['link']: p for p in load(folder, 'highlights/post_ideas.json') if p.get('link')}
    try:
        plain = {a['id']: a for a in load(folder, 'highlights/school_acts.json') if a.get('id')}
    except OSError:
        plain = {}

    def say(keep, x, reason=''):
        if explain:
            log(f"  {'KEEP' if keep else 'drop'} {x.get('title', '')[:90]}" + (f' ({reason})' if reason else ''))

    def consider(topic, x, seen_day, why, make):
        nonlocal newest
        if seen_day and seen_day > newest:
            newest = seen_day
        if not seen_day or seen_day < since or x.get('link') in links:
            return
        links.add(x.get('link'))                # one look per link: a judge's pick of a dropped item stays dropped
        reason = why(x, today)
        if not reason and topic != 'scholarship':
            twin = next((r for t, r, _ in kept if t == 'scholarship' and same_call(r, x)), None)
            if twin:
                reason = f"the same call as «{twin['title'][:60]}»"
        say(not reason, x, reason)
        if not reason:
            kept.append((topic, x, make))

    for x in load(folder, 'announcements/scholarships.json'):
        consider('scholarship', x, day(x.get('first_seen')), why_not_scholarship, scholarship_item)
    for x in load(folder, 'announcements/opendays.json'):
        consider('event', x, day(x.get('first_seen')), why_not_event, event_item)
    for x in load(folder, 'announcements/pms_calls.json'):
        consider('pms', x, day(x.get('first_seen')), why_not_pms, pms_item)
    for x in load(folder, 'highlights/highlights.json'):
        s = (ideas.get(x.get('link')) or {}).get('score')
        consider('act', x, day(x.get('first_seen')), why_not_highlight,
                 lambda x, t, a, s=s: act_item(x, t, a, s, plain.get(x.get('id'))))

    # the judge's other picks (no alert took them): score 3, and not about a date that has passed
    def why_not_pick(p, today):
        if p.get('score') != 3:
            return f"judge's score {p.get('score')}"
        last = last_date(p.get('summary') or '', today.year)
        if last and (last - today).days < MIN_DAYS:
            return f'its last date, {last}, is too close or past'
        return ''
    for p in ideas.values():
        consider('pick', dict(p, id='', kind='idea'), day(p.get('judged')), why_not_pick,
                 lambda x, t, a: act_item(x, t, a, 3))

    # several calls of one provider in one run (one foundation's calls for each level) are one lead for the research
    out, by_provider = [], {}
    for topic, x, make in kept:
        if topic == 'scholarship' and x.get('provider'):
            by_provider.setdefault(re.sub(r'(ου|ος|ων)\b', '', norm(x['provider'])), []).append(x)
    first_of = {id(v[0]): [o['title'] for o in v[1:]] for v in by_provider.values()}
    later = {id(o) for v in by_provider.values() for o in v[1:]}
    for topic, x, make in kept:
        if id(x) in later:
            say(False, x, 'folded into the first call of the same provider')
            continue
        angle = (ideas.get(x.get('link')) or {}).get('angle', '') if (ideas.get(x.get('link')) or {}).get('score') == 3 else ''
        if topic == 'scholarship':
            out.append(make(x, today, angle, first_of.get(id(x), [])))
        else:
            out.append(make(x, today, angle))
    return out, newest


def collect(run, explain=False):
    folder = os.environ.get('OBSERVER_EXPORTS')
    if not folder or not os.path.isdir(folder):
        raise RuntimeError('OBSERVER_EXPORTS is not a folder (the data/exports folder of educoach-data-pipeline)')
    today = today_athens()
    last = day(run.cursor('observer_until'))
    since = (last - dt.timedelta(days=OVERLAP_DAYS)) if last else today - dt.timedelta(days=FIRST_WINDOW)
    log(f'  observer items first seen since {since}')
    items, newest = select(folder, today, since, explain)
    run.post(SOURCE, items, {'observer_until': max(newest, last or newest).isoformat()})
    log(f'  {len(items)} items')
