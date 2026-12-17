"""各分頁標題區右邊放首頁小島上的建築特寫圖（/assets/home/d_<key>.webp）。
用法：python3 scripts/imq_sec_banner.py <html路徑> <key>（就地改；重跑會先拿掉舊的，不會重複）。
產生程式也呼叫 apply()：build_long_track_index.py（系統）、stock_dash_page/assemble_prod.py（研究）。
其他頁（選股、台股選股、市場、回測）沒有產生程式，直接改在 docs 裡。圖的原檔在 ~/dd5-pilot/home_art/。"""
import re,sys
from pathlib import Path
# key: (建築, 標題區開頭標籤, 圖的取景位置, 透明度)
B={'pick':('果園','<div class="ck-phead">','50% 40%',.95),'sys':('風車','<div class="page-hdr">','60% 30%',.95),
   'obs':('天文台','<header class="cover">','55% 30%',.4),'mkt':('燈塔','<div class="mc-phead">','92% 35%',.95),
   'sim':('帆船','<div class="page-hdr">','70% 55%',.95)}
CSS="""<style id="sec-ban-css">
.has-ban{position:relative;overflow:hidden}
.has-ban>.sb-img{position:absolute;right:0;top:0;height:100%;width:min(56%,860px);object-fit:cover;pointer-events:none;z-index:0;
 -webkit-mask-image:linear-gradient(90deg,transparent 0,rgba(0,0,0,.4) 30%,#000 70%),linear-gradient(0deg,transparent 0,#000 22%);-webkit-mask-composite:source-in;
 mask-image:linear-gradient(90deg,transparent 0,rgba(0,0,0,.4) 30%,#000 70%),linear-gradient(0deg,transparent 0,#000 22%);mask-composite:intersect}
.has-ban>:not(.sb-img){position:relative;z-index:1}
@media(max-width:700px){.has-ban>.sb-img{width:100%;opacity:.28!important}}
</style>"""
def apply(s,k):
    n,tag,pos,op=B[k]
    s=re.sub(r'<!-- SEC-BAN -->.*?<!-- /SEC-BAN -->','',s,flags=re.S)
    s=re.sub(r' has-ban(?=")','',s)
    assert s.count(tag)>=1, tag
    i=s.index(tag); new=tag.replace('">',' has-ban">')
    img=f'<!-- SEC-BAN --><img class="sb-img" src="/assets/home/d_{k}.webp" alt="" aria-hidden="true" style="object-position:{pos};opacity:{op}"><!-- /SEC-BAN -->'
    s=s[:i]+new+img+s[i+len(tag):]
    j=s.index('</head>'); return s[:j]+'<!-- SEC-BAN -->'+CSS+'<!-- /SEC-BAN -->'+s[j:]
if __name__=='__main__':
    p=Path(sys.argv[1]); p.write_text(apply(p.read_text(),sys.argv[2]))
