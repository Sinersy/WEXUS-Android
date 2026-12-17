from pathlib import Path
root=Path(__file__).parent/'assets'
s=(root/'index.html').read_text();s=s.replace("script-src 'self' 'unsafe-inline' 'unsafe-eval'","script-src 'unsafe-inline' 'unsafe-eval'")
for name in ['vue.global.js','android-api.js']:
 code=(root/name).read_text();assert '</script' not in code.lower(),name
 s=s.replace(f'<script src="{name}"></script>',f'<script>{code}</script>')
(root/'bundled.html').write_text(s)
