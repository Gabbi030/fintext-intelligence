"""Rebuild the portfolio figures from published aggregates, without network access.

Run with Python 3.10+ and an empty destination directory. Review any edits
to the draw.io working copy before replacing an exported figure.
"""
import argparse
from html import escape
from pathlib import Path
import xml.etree.ElementTree as ET

# Thesis, Table 6. Code, name, original posts, original comments, retained total.
STOCKS = [
    ("002506", "协鑫集成", 1380, 4320, 4196),
    ("002475", "立讯精密", 786, 2264, 2193),
    ("002263", "大东南", 1324, 3896, 3708),
    ("002418", "康盛股份", 1496, 4688, 4451),
]
# Table 7, last row. N, mean, standard deviation, minimum, maximum.
SUMMARY = 88, 165.3, 43.1, 72, 248
# 002506 softmark, 2026-03-23 through 31. Clean documents and distinct
# successful predictions joined to the clean document's recorded date.
CLEAN = [3, 3, 41, 8, 4, 15, 2, 147, 62]
COVERED = [2, 0, 12, 4, 0, 5, 1, 47, 19]

INK, TEAL, MUTED = "#17324D", "#147D80", "#496579"
LIGHT, PALE, RULE = "#E6F5F3", "#F2F6F9", "#D5E1E8"
GOLD, BROWN = "#FFF3D9", "#894D00"
FONT = "Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif"


class Chart:
    def __init__(self, title, sub, number, height, source):
        self.h = height
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{height}" '
            f'viewBox="0 0 1280 {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(sub)}</desc>',
            f'<g font-family="{FONT}" fill="{INK}">',
        ]
        self.rect(0, 0, 1280, height, "white")
        self.rect(46, 37, 7, 37, TEAL)
        self.text(70, 68, title, 35, INK, True)
        self.text(1232, 62, number, 21, TEAL, True, "end")
        self.text(48, 114, sub, 22, MUTED)
        self.rect(48, height-65, 1184, 2, RULE)
        self.text(48, height-25, source, 19, MUTED)

    def text(self, x, y, label, size=23, color=INK, bold=False, align="start"):
        self.svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                        f'font-weight="{700 if bold else 400}" text-anchor="{align}">'
                        f'{escape(str(label))}</text>')

    def rect(self, x, y, w, h, color, radius=0):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                        f'rx="{radius}" fill="{color}"/>')

    def write(self, out, name):
        (out / (name + ".svg")).write_text("\n".join(self.svg + ["</g></svg>", ""]), encoding="utf8")


def sample(out):
    posts, replies, valid = [sum(row[j] for row in STOCKS) for j in (2, 3, 4)]
    total = posts + replies
    assert (posts, replies, total, valid) == (4986, 15168, 20154, 14548)
    c = Chart("四只股票各贡献了多少文本？", "2026 年 3 月定向样本 · 单位为条。保留率 = 有效文本 ÷ 同一股票的原始帖评合计。", "研究   01", 705,
              "Paper-reported   /   毕业论文表 6（第 30–31 页）    ·    保留率按表内计数复算，清洗后仅有合计数。")
    for x, label in [(48,"公司 / 代码"),(704,"帖子"),(824,"评论"),(953,"原始合计"),(1082,"有效合计"),(1228,"保留率")]:
        c.text(x, 175, label, 22, MUTED, True, "start" if x==48 else "end")
    for x, label, color in [(215,"原始帖子",INK),(397,"原始评论",TEAL)]:
        c.rect(x,157,18,18,color,3)
        c.text(x+28,175,label,21,color)
    scale = 378 / max(p+r for _,_,p,r,_ in STOCKS)
    for i, (code, name, p, r, v) in enumerate(STOCKS):
        y=205+i*90
        c.rect(48,y-10,1184,1,RULE)
        c.text(48,y+23,name,25,INK,True)
        c.text(48,y+53,code,20,MUTED)
        c.rect(215,y+12,p*scale,30,INK)
        c.rect(215+p*scale,y+12,r*scale,30,TEAL)
        for x,num in zip((704,824,953,1082),(p,r,p+r,v)):
            c.text(x,y+36,f"{num:,}",25,INK,x==1082,"end")
        c.text(1228,y+36,f"{v/(p+r):.2%}",25,TEAL,True,"end")
    c.rect(36,562,1208,61,LIGHT,9)
    c.text(48,602,"四股合计",25,INK,True)
    for x,value in zip((704,824,953,1082,1228),("4,986","15,168","20,154","14,548",f"{valid/total:.2%}")):
        c.text(x,602,value,25,TEAL if x==1228 else INK,True,"end")
    c.write(out,"01-sample")


# The same semantic IDs and labels drive the three flow representations.
NODES = [
    ("sources", "01   数据来源", "东方财富股吧 · Tushare 日行情", 48, 158, 354, PALE),
    ("selection", "02   定向选样", "按关注度、价格与讨论特征选 4 股", 462, 158, 356, PALE),
    ("raw", "03   原始文本", "4,986 帖 + 15,168 评论", 878, 158, 354, PALE),
    ("clean", "04   清洗与归属", "保留 14,548 条有效文本", 878, 330, 354, LIGHT),
    ("labels", "05   标注与指标设计", "判断立场、依据及回应关系", 462, 330, 356, LIGHT),
    ("panel", "06   股票 × 交易日", "4 股 × 22 日 = 88 个观测", 48, 330, 354, INK),
    ("returns", "07   后续收益分析", "按股日匹配行情，比较 T+1、T+3 累计超额收益窗口，另考察 T+2、T+5", 48, 502, 1184, PALE),
]
EDGES = list(zip(NODES,NODES[1:]))


def design(out):
    mermaid = ["flowchart TD"]
    for key,t,d,*_ in NODES:
        mermaid.append(f'  {key}["{t}<br/>{d}"]')
    mermaid.extend(f"  {a[0]} --> {b[0]}" for a,b in EDGES)
    (out/"02-design.mmd").write_text("\n".join(mermaid)+"\n",encoding="utf8")
    title = "从 20,154 条文本到 88 个股票—交易日观测"
    sub = "2026 年 3 月 · 同一股票同一交易日的文本聚合为一行，回归可用行数随收益窗口变化。"
    foot = "Paper-reported   /   毕业论文 §3.1–3.5、表 6、§4.3–4.4    ·    研究设计示意，完整股日面板尚未独立重建。"
    c = Chart(title,sub,"研究   02",714,foot)
    doc=ET.Element("mxfile",host="app.diagrams.net")
    page=ET.SubElement(doc,"diagram",id="research",name="研究设计")
    graph=ET.SubElement(page,"mxGraphModel",pageWidth="1280",pageHeight="714",grid="1",page="1")
    root=ET.SubElement(graph,"root")
    ET.SubElement(root,"mxCell",id="0")
    ET.SubElement(root,"mxCell",id="1",parent="0")

    def cell(key, value, style, x, y, w, h):
        node=ET.SubElement(root,"mxCell",id=key,value=value,style=style+"fontFamily=Microsoft YaHei;",vertex="1",parent="1")
        ET.SubElement(node,"mxGeometry",x=str(x),y=str(y),width=str(w),height=str(h),attrib={"as":"geometry"})

    for k,txt,y,size in [("title",title,26,34),("subtitle",sub,77,22),("source",foot,652,19)]:
        cell(k,txt,f"text;align=left;fontSize={size};fontColor={INK};",48,y,1184,55)
    for key,t,d,x,y,w,bg in NODES:
        fg="white" if bg==INK else INK
        c.rect(x,y,w,118,bg,15)
        c.text(x+w/2,y+47,t,26,fg,True,"middle")
        c.text(x+w/2,y+87,d,20 if key=="selection" else 21,fg,False,"middle")
        cell(key,t+"\n"+d,f"rounded=1;arcSize=12;whiteSpace=wrap;html=0;strokeColor=none;fillColor={bg};fontSize=20;fontColor={fg};",x,y,w,118)
    for a,b in EDGES:
        x,y,w=a[3:6]
        if a[4]!=b[4]:
            sx,sy=x+w/2,y+118
            dx,dy,ex,ey,ix,iy=0,1,.5,1,w/(2*b[5]),0
        else:
            dx=1 if b[3]>x else -1
            dy,ex,ey,ix,iy=0,(dx+1)/2,.5,(1-dx)/2,.5
            sx,sy=x+ex*w,y+59
        tipx,tipy=sx+dx*48,sy+dy*45
        c.svg.append(f'<path d="M{sx},{sy} L{tipx},{tipy}" stroke="{TEAL}" stroke-width="3"/>')
        c.svg.append(f'<path d="M{tipx},{tipy} l{-dx*12+dy*7},{-dy*12+dx*7} l{-dy*14},{-dx*14} Z" fill="{TEAL}"/>')
        edge=ET.SubElement(root,"mxCell",id=a[0]+"_"+b[0],source=a[0],target=b[0],parent="1",edge="1",
            style=f"endArrow=block;strokeWidth=3;strokeColor={TEAL};exitX={ex};exitY={ey};entryX={ix};entryY={iy};")
        ET.SubElement(edge,"mxGeometry",relative="1",attrib={"as":"geometry"})
    (out/"02-design.drawio").write_bytes(ET.tostring(doc,encoding="utf-8"))
    c.write(out,"02-design")

def labels(out):
    c=Chart("先判断立场，再识别论证关系", "论文附录 A 记载 200 条人工金标。下方按文本类型分组，分母为论文所述金标样本。", "研究   03", 625,
            "Paper-reported   /   毕业论文表 1–4、附录 A    ·    工程对照来自 002506 历史批次的 Gold 抽样与任务核验。")
    w=1184*22/200
    c.rect(48,153,w,58,INK)
    c.rect(48+w,153,1184-w,58,TEAL)
    c.text(48+w/2,190,"帖子 22",22,"white",True,"middle")
    c.text(48+w+(1184-w)/2,190,"评论 178",23,"white",True,"middle")
    for x,title,one,two in [
        (48,"第一层    情绪与立场","针对目标股票识别看多、看空或中性。","目标不清或语境不足时保留“无法判断”。"),
        (652,"第二层    依据与逻辑关系","判断主张是否有依据，识别支持与反驳。","对立双方引用不同事实或解释时，核查证据冲突。")]:
        c.rect(x,241,580,148,PALE,12)
        c.text(x+22,282,title,26,TEAL,True)
        c.text(x+22,326,one,22)
        c.text(x+22,362,two,21)
    c.text(48,440,"论文流程",23,INK,True)
    c.text(205,440,"人工金标校准    →    LLM 预标注    →    分层抽查与人工复核",23)
    c.rect(48,470,1184,65,GOLD,9)
    c.text(68,511,"工程边界    另有 200 个抽样任务，未恢复可核验的人工结果，无法证明与上述金标逐条对应。",22,BROWN,True)
    c.write(out,"03-labels")


def features(out):
    c=Chart("同一股票、同一交易日，如何度量讨论分歧？", "4 股 × 22 日，基础面板 88 行。每项按股日分别计算，分母随分析对象变化。", "研究   04", 712,
            "Paper-reported   /   毕业论文第 25–26 页式（1）至（4）及表 7    ·    研究定义，工程候选字段不能直接替代。")
    for x,s in [(62,"指标与来源"),(426,"论文定义"),(879,"解释")]:
        c.text(x,170,s,21,MUTED,True)
    rows=[
        ("情绪均值","Emotion Mean","（看多数 − 看空数）÷ D","立场标签 · D = 看多 + 看空 + 中性","净方向偏向哪一侧？"),
        ("情绪分布极化度","Emotion Distribution","1 − | 看多数/D − 看空数/D |","立场标签 · 沿用上行的分母 D","两种占比有多接近？"),
        ("反驳占比","Rebuttal Ratio","反驳关系数 ÷ 有效回应关系数","直接回应与反驳关系","有多少回应明确反驳？"),
        ("证据冲突占比","Evidence Conflict Share","冲突文本对或单元数 ÷ 有效逻辑样本数","主张和依据 · 计数单元仍需确认","对立观点的依据是否不同？")]
    for i,(name,en,formula,base,why) in enumerate(rows):
        y=190+i*98
        c.rect(48,y,1184,88,GOLD if i==1 else PALE,9)
        c.text(65,y+35,name,24,INK,True)
        c.text(65,y+67,en,19,MUTED)
        c.text(426,y+35,formula,22,INK,True)
        c.text(426,y+67,base,19,MUTED)
        c.text(879,y+35,why,22)
        if i==1:
            c.text(879,y+67,"待核验 · 式（2）与表 7 冲突",20,BROWN,True)
    c.text(48,614,"式（2）等于 1 减去情绪均值的绝对值。全为中性与多空各半都会得到 1，解释时须区分。",21,BROWN)
    c.write(out,"04-features")


def summary(out):
    n,avg,sd,lo,hi=SUMMARY
    assert round(sum(x[-1] for x in STOCKS)/n,1)==avg
    c=Chart("单个股日有多少条有效文本？", "2026 年 3 月 · 4 只股票共 88 个股日，每个股日作为一个观测。单位为条 / 股日。", "研究   05", 448,
            "Paper-reported   /   毕业论文表 7 末行，表 6 合计用于核算均值    ·    横线为最小至最大值，非置信区间。")
    pos=lambda v: 82+v*4
    for t in range(0,276,50):
        c.rect(pos(t),211,2,48,RULE)
        c.text(pos(t),291,t,20,MUTED,False,"middle")
    c.rect(pos(0),232,1100,4,RULE)
    c.rect(pos(lo),229,pos(hi)-pos(lo),10,TEAL)
    for v,title in [(lo,"最小"),(avg,"均值"),(hi,"最大")]:
        c.rect(pos(v)-5,215,10,38,INK,4)
        c.text(pos(v),191,f"{title}  {v}",26,INK,True,"middle")
    c.text(48,350,f"论文报告标准差 {sd} 条。按表 6 复算，14,548 ÷ 88 ≈ {avg} 条，与表 7 报告均值一致。",23)
    c.write(out,"05-volume")


def dates(out):
    assert sum(CLEAN)==285 and sum(COVERED)==90 and all(a>=b for a,b in zip(CLEAN,COVERED))
    c=Chart("哪些记录日期的文档有成功预测？","002506 单批次 · 2026 年 3 月 23–31 日，按清洗文档的记录日期分组。单位为文档数。","工程   01",610,
            "来源   20260409_103659_002506_softmark  ·  Round 03 日表与 Round 06-B 脱敏回放，按 doc_id 关联。")
    for x,s,color in [(48,"清洗任务 285",MUTED),(310,"其中有成功预测 90",TEAL)]:
        c.rect(x,151,20,20,color)
        c.text(x+34,170,s,22,color,True)
    for i,(a,b) in enumerate(zip(CLEAN,COVERED)):
        x=118+130*i
        for off,v,color in [(-24,a,MUTED),(24,b,TEAL)]:
            h=v*1.63
            c.rect(x+off-19,462-h,38,h,color)
            c.text(x+off,450-h,v,21,color,True,"middle")
        c.text(x,500,f"03/{23+i}",21,INK,False,"middle")
    c.rect(48,462,1184,2,RULE)
    c.text(48,539,"每个成功文档仅计一次。日期含周末，未经交易日对齐，也不表示模型运行时间。",20,MUTED)
    c.write(out,"06-coverage-by-date")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    out=parser.parse_args().destination
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        parser.error("Choose an empty output directory to preserve existing edits.")
    for render in (sample,design,labels,features,summary,dates):
        render(out)
