"""Page de référence de l'API v1 (0.3.2) : servie par l'instance, sans aucune ressource
extérieure (ni police, ni script, ni feuille de style venus d'ailleurs). Elle lit
`/api/v1/openapi.json` et présente chaque route, ses paramètres et ses schémas."""

PAGE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>API Setlines, version 1</title>
<style>
:root { color-scheme: light dark; --ink: #1d2733; --muted: #5b6876; --line: #d8dee5;
  --soft: #f3f6f9; --accent: #1f5f8b; }
@media (prefers-color-scheme: dark) { :root { --ink: #e6ebf0; --muted: #a3afbb;
  --line: #34404c; --soft: #1b232c; --accent: #7cb6df; } body { background: #11181f; } }
body { font: 15px/1.5 system-ui, sans-serif; color: var(--ink); margin: 0; }
main { max-width: 960px; margin: 0 auto; padding: 24px 20px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; } h2 { font-size: 19px; margin: 32px 0 8px; }
p, li { color: var(--ink); } .muted { color: var(--muted); }
code, pre { font: 13px/1.45 ui-monospace, monospace; background: var(--soft);
  border-radius: 4px; padding: 1px 4px; }
pre { padding: 12px; overflow-x: auto; }
.route { border: 1px solid var(--line); border-radius: 6px; margin: 10px 0; }
.route summary { cursor: pointer; padding: 10px 12px; display: flex; gap: 10px; flex-wrap: wrap; }
.verb { font-weight: 700; min-width: 3.5em; color: var(--accent); }
.body { padding: 0 12px 12px; border-top: 1px solid var(--line); }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
td, th { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line);
  vertical-align: top; }
</style>
</head>
<body>
<main>
<h1>API Setlines, version 1</h1>
<p id="intro" class="muted">Chargement de la description…</p>
<h2>Se connecter</h2>
<p>Créez un jeton dans <strong>Mes sessions</strong> (votre administration doit avoir activé
l'API et vous avoir autorisé), puis envoyez-le dans chaque requête :</p>
<pre>curl -H "Authorization: Bearer stl_…" <span id="base"></span>/api/v1/projects</pre>
<p>Le jeton agit en votre nom, avec vos droits : un projet que vous ne voyez pas répond 404,
les montants et les risques suivent votre rôle. 401 : jeton absent, inconnu, révoqué ou expiré ;
403 : activation, autorisation ou portée manquante ; 429 : débit dépassé (en-tête
<code>Retry-After</code>). Tout refus répond
<code>{"detail": "texte", "code": "project.not_found", "field": "…"}</code> : testez le
<code>code</code>, stable, plutôt que le texte. Description complète :
<a href="openapi.json">openapi.json</a> (schéma <code>ErrorBody</code>).</p>
<p>Assistant extérieur (MCP) : <code><span class="base"></span>/mcp</code>, même jeton.</p>
<h2>Routes</h2>
<div id="routes"></div>
<h2>Schémas</h2>
<div id="schemas"></div>
</main>
<script>
(function () {
  var base = location.origin;
  document.getElementById('base').textContent = base;
  Array.prototype.forEach.call(document.querySelectorAll('.base'), function (e) {
    e.textContent = base;
  });
  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function typeOf(s) {
    if (!s) return '';
    if (s.$ref) return s.$ref.split('/').pop();
    if (s.anyOf) return s.anyOf.map(typeOf).join(' | ');
    if (s.type === 'array') return typeOf(s.items) + '[]';
    if (s.enum) return s.enum.join(' | ');
    return s.type || '';
  }
  fetch('openapi.json').then(function (r) { return r.json(); }).then(function (spec) {
    document.getElementById('intro').textContent = spec.info.description;
    var routes = document.getElementById('routes');
    Object.keys(spec.paths).forEach(function (path) {
      var ops = spec.paths[path];
      Object.keys(ops).forEach(function (verb) {
        var op = ops[verb];
        var d = el('details', null, 'route');
        var s = el('summary');
        s.appendChild(el('span', verb.toUpperCase(), 'verb'));
        s.appendChild(el('code', path));
        s.appendChild(el('span', op.summary || '', 'muted'));
        d.appendChild(s);
        var b = el('div', null, 'body');
        if (op.description) b.appendChild(el('p', op.description));
        (op.parameters || []).forEach(function (p) {
          b.appendChild(el('p', p.name + ' (' + p.in + ', ' + typeOf(p.schema) + ')' +
            (p.required ? ', obligatoire' : '') + (p.description ? ' : ' + p.description : '')));
        });
        var body = op.requestBody && op.requestBody.content['application/json'];
        if (body) b.appendChild(el('p', 'Corps : ' + typeOf(body.schema)));
        Object.keys(op.responses || {}).forEach(function (code) {
          var c = op.responses[code].content;
          var t = c && c['application/json'] ? typeOf(c['application/json'].schema) : '';
          b.appendChild(el('p', 'Réponse ' + code + (t ? ' : ' + t : ''), 'muted'));
        });
        d.appendChild(b);
        routes.appendChild(d);
      });
    });
    var schemas = document.getElementById('schemas');
    var all = (spec.components || {}).schemas || {};
    Object.keys(all).sort().forEach(function (name) {
      var sc = all[name];
      var d = el('details', null, 'route');
      var s = el('summary');
      s.appendChild(el('code', name));
      if (sc.description) s.appendChild(el('span', sc.description, 'muted'));
      d.appendChild(s);
      var b = el('div', null, 'body');
      var t = el('table');
      Object.keys(sc.properties || {}).forEach(function (k) {
        var p = sc.properties[k];
        var tr = el('tr');
        tr.appendChild(el('td')).appendChild(el('code', k));
        tr.appendChild(el('td', typeOf(p)));
        tr.appendChild(el('td', p.description || '', 'muted'));
        t.appendChild(tr);
      });
      b.appendChild(t);
      d.appendChild(b);
      schemas.appendChild(d);
    });
  }).catch(function () {
    document.getElementById('intro').textContent = 'Description indisponible.';
  });
})();
</script>
</body>
</html>
"""
