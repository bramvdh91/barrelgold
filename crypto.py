"""Answer boxes and the crypto grid for build_site.py.

In tour.md, put {{antwoord <answer>}} on its own line inside an "::: opdracht" block. Questions are
numbered in the order these appear. {{crypto}} places the final grid: one row per answer, shifted so
that one letter of each answer lands in a single highlighted column. Read top to bottom, that column
spells "kolomwoord" from tour.json, which needs exactly as many letters as there are answers.

The answers themselves never reach the page: only each answer's length and which of its letters goes
in the column. Participants' input is kept in the phone's localStorage.
"""
import html, itertools, json, re, unicodedata


def norm(text):
    """'Pius XI' -> 'PIUSXI': capitals only, accents stripped, spaces and signs dropped."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if "A" <= c.upper() <= "Z" and c.isascii()).upper()


def plan(answers, word):
    """answers: normalized, in question order. Returns (rows, error); rows in grid order as
    {"q": question number, "len": length, "key": index of the column letter, "pad": empty cells before}.
    Each letter of word gets its own answer; of all ways to do that, the narrowest grid wins."""
    word = norm(word or "")
    if not word:
        return None, "geen 'kolomwoord' in tour.json"
    if len(word) != len(answers):
        return None, f"'kolomwoord' {word} heeft {len(word)} letters, maar er zijn {len(answers)} antwoorden"
    for i, c in enumerate(word):
        if not any(c in a for a in answers):
            return None, f"de {c} op plaats {i + 1} komt in geen enkel antwoord voor"
    cand = [sorted(((j, k) for j, a in enumerate(answers) for k, ch in enumerate(a) if ch == c),
                   key=lambda jk: abs(jk[1] - len(answers[jk[0]]) / 2)) for c in word]
    order = sorted(range(len(word)), key=lambda i: len(cand[i]))      # fewest choices first
    best = [None, None]
    steps = [0]

    def walk(n, used, left, right, chosen):
        steps[0] += 1
        if best[0] is not None and (left + right >= best[0] or steps[0] > 300000):
            return
        if n == len(order):
            best[0], best[1] = left + right, dict(chosen)
            return
        i = order[n]
        for j, k in cand[i]:
            if j not in used:
                used.add(j)
                chosen[i] = (j, k)
                walk(n + 1, used, max(left, k), max(right, len(answers[j]) - k), chosen)
                used.discard(j)
                del chosen[i]

    walk(0, set(), 0, 0, {})
    if best[1] is None:
        return None, "de letters zijn niet zo over de antwoorden te verdelen dat elk antwoord er één levert"
    left = max(k for _, k in best[1].values())
    return [{"q": best[1][i][0] + 1, "len": len(answers[best[1][i][0]]), "key": best[1][i][1],
             "pad": left - best[1][i][1]} for i in range(len(word))], None


def check_words(answers, words):
    """For --kolomwoord: say per word whether it fits."""
    for w in words:
        rows, err = plan(answers, w)
        if rows:
            letters = ", ".join(f"{norm(w)[n]}→vraag {r['q']}" for n, r in enumerate(rows))
            print(f"  ✓ {norm(w)}  ({letters})")
        else:
            print(f"  ✗ {norm(w)}: {err}")


ANSWER_RE = re.compile(r"^\{\{antwoord\s+(.+?)\}\}[ \t]*$", re.M)


def collect(md):
    return [norm(m.group(1)) for m in ANSWER_RE.finditer(md)]


def expand(md, cfg, L=None):
    """Replace {{antwoord ...}} and {{crypto}}; append the script. Returns the new markdown."""
    answers = collect(md)
    if not answers:
        if "{{crypto}}" in md:
            print("   ! {{crypto}} staat in tour.md, maar er is geen enkel {{antwoord ...}}")
        return re.sub(r"^\{\{crypto\}\}\s*$", "", md, flags=re.M)
    for n, a in enumerate(answers, 1):
        if not a:
            print(f"   ! vraag {n}: het antwoord heeft geen letters")
    rows, err = plan(answers, cfg.get("kolomwoord"))
    if err:
        print(f"   ! crypto: {err}. Het raster komt er zonder oplossingskolom.")
        rows = [{"q": n, "len": len(a), "key": -1, "pad": 0} for n, a in enumerate(answers, 1)]
    else:
        print(f"   crypto: {len(answers)} antwoorden, kolomwoord {norm(cfg['kolomwoord'])}")
    key = {r["q"]: r["key"] for r in rows}

    counter = itertools.count(1)

    def box(m):
        q = next(counter)
        return (f'\n<div class="antwoord" id="vraag-{q}" data-q="{q}" data-len="{len(answers[q - 1])}" '
                f'data-key="{key[q]}"></div>\n')

    md = ANSWER_RE.sub(box, md)
    grid = (f'<div class="crypto" style="--w:{max(r["pad"] + r["len"] for r in rows)}">'
            '<p class="crypto-leeg">Vul je antwoorden in bij de vragen; ze verschijnen hier vanzelf.</p></div>')
    if re.search(r"^\{\{crypto\}\}\s*$", md, flags=re.M):
        md = re.sub(r"^\{\{crypto\}\}\s*$", lambda _: "\n" + grid + "\n", md, flags=re.M)
    else:
        print("   ! er staan antwoorden in tour.md, maar geen {{crypto}}: het raster komt niet op de pagina")
    data = json.dumps({"rows": rows, "key": cfg.get("storage_key", "bgr-antwoorden")})
    return md.rstrip() + "\n\n<script>" + JS.replace("__DATA__", data.replace("</", "<\\/")) + "</script>\n"


JS = r"""(function(){
var D=__DATA__,ROWS=D.rows,KEY=D.key;
function load(){try{return JSON.parse(localStorage.getItem(KEY)||'{}')||{}}catch(e){return{}}}
function save(o){try{localStorage.setItem(KEY,JSON.stringify(o))}catch(e){}}
function each(sel,f){Array.prototype.forEach.call(document.querySelectorAll(sel),f)}
function norm(s){s=s||'';if(s.normalize)s=s.normalize('NFD').replace(/[̀-ͯ]/g,'');return s.toUpperCase().replace(/[^A-Z]/g,'')}
function esc(c){return c.replace(/[&<>"]/g,function(x){return'&#'+x.charCodeAt(0)+';'})}
var ans=load();
function cells(txt,len,key,pad){var h='',i;
  for(i=0;i<(pad||0);i++)h+='<span class="v leeg"></span>';
  for(i=0;i<len;i++){var c=txt.charAt(i)||'';
    h+='<span class="v'+(i===key?' sleutel':'')+(c?' vol':'')+'">'+esc(c)+'</span>'}
  return h}
function render(){
  each('.antwoord',function(el){var q=el.getAttribute('data-q'),len=+el.getAttribute('data-len'),
      key=+el.getAttribute('data-key'),t=norm(ans[q]),msg=el.querySelector('.telt');
    el.querySelector('.vakjes').innerHTML=cells(t,len,key);
    msg.textContent=!t?'':t.length===len?'Past in het raster ✓':t.length+' van de '+len+' letters';
    msg.className='telt'+(t&&t.length!==len?' fout':'')});
  each('.crypto',function(el){var h='',sol='',any=false,hasKey=false;
    ROWS.forEach(function(r){var t=norm(ans[r.q]);if(t)any=true;if(r.key>=0)hasKey=true;
      h+='<a class="rij" href="#vraag-'+r.q+'"><span class="nr">'+r.q+'</span><span class="vs">'+cells(t,r.len,r.key,r.pad)+'</span></a>';
      sol+='<span class="v sleutel'+(t.charAt(r.key)?' vol':'')+'">'+esc(r.key>=0?t.charAt(r.key):'')+'</span>'});
    el.innerHTML=h+(hasKey?'<p class="oplossing"><span class="lbl">Oplossing</span><span class="vs">'+sol+'</span></p>':'')
      +(any?'':'<p class="crypto-leeg">Vul je antwoorden in bij de vragen; ze verschijnen hier vanzelf.</p>')});
}
each('.antwoord',function(el){var q=el.getAttribute('data-q'),len=el.getAttribute('data-len');
  el.innerHTML='<label for="in-'+q+'">Antwoord vraag '+q+' <span class="len">('+len+' letters)</span></label>'
    +'<input id="in-'+q+'" type="text" autocomplete="off" autocorrect="off" autocapitalize="characters" spellcheck="false" enterkeyhint="done">'
    +'<div class="vakjes" aria-hidden="true"></div><p class="telt" aria-live="polite"></p>';
  var inp=el.querySelector('input');inp.value=ans[q]||'';
  inp.addEventListener('input',function(){ans[q]=inp.value;save(ans);render()});
  inp.addEventListener('keydown',function(e){if(e.key==='Enter')inp.blur()});
  el.querySelector('.vakjes').addEventListener('click',function(){inp.focus()});
});
render();
})();"""
