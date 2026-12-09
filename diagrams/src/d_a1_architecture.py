"""A1 · Architecture: one agent app in three clouds, joined by a MirrorMaker 2 mesh.

Drawn from ADR 0003 (clusters), 0004 (Kafka), 0005 (topics), 0006 (mesh), 0007 (connectivity), 0009 (app),
0010 (state) and 0011 (models). Each component carries its ADR and that ADR's status; nothing is deployed."""
from lib import Canvas, text_width

ID, SLUG = "A1", "architecture"

W = 2160
S = 13.5          # body size for cards
GAP = 64          # between cloud columns
RG = 64           # vertical gap between card rows inside a cluster (room for arrow labels)

CLOUDS = [
    # alias, cloud label, cluster label, model platform, egress
    ("aws", "AWS · us-east-2", "EKS", "Amazon Bedrock", "NAT gateway Elastic IP"),
    ("gcp", "Google Cloud · us-east1", "GKE Standard", "Vertex AI, region global", "Cloud NAT reserved address"),
    ("azure", "Azure · resource group location", "AKS", "Microsoft Foundry", "NAT Gateway static IP"),
]
ALIASES = [c[0] for c in CLOUDS]


def others(alias):
    return [a for a in ALIASES if a != alias]


def specs(alias, model, egress):
    """The cards of one cloud: key -> (title, sub, body, accent, status)."""
    o1, o2 = others(alias)
    return {
        "client": ("Clients", None, ["HTTP to this cloud's own api address; no global load balancer"],
                   "brown", None),
        "model": (f"Claude via {model}", "ADR 0011", ["workload identity, no API key",
                                                      "Anthropic API as the fallback"], "grey", "proposed"),
        "api": ("`agents` api", "ADR 0009", ["`POST /runs` publishes a run request",
                                             "read model of runs from all three clouds, SSE events"],
                "teal", "proposed"),
        "worker": ("`agents` worker", "ADR 0009", ["runs the supervisor graph in one process",
                                                   "publishes lifecycle events of each run"], "teal", "proposed"),
        "kafka": (f"Kafka `{alias}` · Strimzi, KRaft", "ADR 0004, ADR 0005",
                  ["3 dual-role nodes, one per zone; internal TLS listener :9093",
                   "`local.agent.run-requests.v1` never leaves this cloud",
                   "`shared.agent.run-events.v1` originates here",
                   f"`{o1}.shared.*`, `{o2}.shared.*`: copies written by MM2"], "blue", "accepted"),
        "pg": ("Postgres · CloudNativePG", "ADR 0010", ["checkpoints of the threads homed here",
                                                       "the read model and processed event ids"], "green", "proposed"),
        "mm2": ("MirrorMaker 2", "ADR 0006", [f"pulls `shared.*` from {o1} and {o2}",
                                             f"writes `{o1}.shared.*` and `{o2}.shared.*` here",
                                             f"connects out from the {egress}"], "violet", "accepted"),
        "lis": ("External listener :9094", "ADR 0007", ["a load balancer per broker, plus bootstrap",
                                                       f"mTLS; users `mm2-{o1}`, `mm2-{o2}` read `shared.*` only",
                                                       "allowlist: the other two clouds' egress IPs"],
                "red", "accepted"),
    }


# fraction of the cluster's inner width each card spans: (left, right)
SPAN = {"model": (0.55, 1.0), "api": (0.0, 0.45), "worker": (0.55, 1.0), "kafka": (0.0, 0.62),
        "pg": (0.68, 1.0), "mm2": (0.0, 0.45), "lis": (0.55, 1.0)}
ROWS = [["api", "worker"], ["kafka", "pg"], ["mm2", "lis"]]


def status_strip(c, x0, x1, y):
    c.text(x0, y + 15, "Status", 15, "faint", bold=True)
    px = x0 + 80
    for lab, key in [("ADR 0001 to 0007", "accepted"), ("ADR 0008 to 0014", "proposed"),
                     ("All three clouds", "notbuilt")]:
        c.text(px, y + 15, lab, 13.5, "ink", bold=True)
        px += text_width(lab, 13.5, True) + 8
        px += c.status(px, y, key) + 30
    return y + 40


def build():
    c = Canvas(ID, "One agent app in three clouds, joined by a MirrorMaker 2 mesh",
               "Each cloud runs the same Kubernetes stack: Kafka, the agents and Postgres. Each cloud's MirrorMaker 2 "
               "pulls the `shared.*` topics of the other two over public TLS listeners, so every cloud sees every run, "
               "while requests, checkpoints and model calls stay in the cloud that received them. Each card names the "
               "ADR it is drawn from and that ADR's status.",
               W, sources="ADR 0003, ADR 0004, ADR 0005, ADR 0006, ADR 0007, ADR 0009, ADR 0010, ADR 0011 "
                          "(docs/adr/), as of 2026-12-09.")
    x0, x1 = c.x0, c.x1
    y = status_strip(c, x0, x1, c.y)

    cw = (x1 - x0 - 2 * GAP) / 3
    CP, KP = 22, 20                      # cloud and cluster padding
    IW = cw - 2 * (CP + KP)              # cluster inner width
    cards = {a: specs(a, m, e) for a, _, _, m, e in CLOUDS}

    def cardw(k):
        lft, rgt = SPAN[k]
        return (rgt - lft) * IW

    def h_of(k):
        return max(c.card(0, 0, cardw(k), t, b, draw=False, size=S, sub=s, status=st)
                   for a in ALIASES for (t, s, b, _, st) in [cards[a][k]])

    hc = max(c.card(0, 0, 0.36 * IW, *cards[a]["client"][:1], cards[a]["client"][2], draw=False, size=S)
             for a in ALIASES)
    hm = h_of("model")
    rowh = [max(h_of(k) for k in row) for row in ROWS]

    top = y + 8                          # clients row
    cloud_top = top + max(hc, 0) + 56
    model_y = cloud_top + 34
    cl_top = model_y + hm + 46           # cluster region top
    ry = [cl_top + 40]
    for h in rowh[:-1]:
        ry.append(ry[-1] + h + RG)
    cl_bot = ry[-1] + rowh[-1] + 26
    cloud_bot = cl_bot + 22

    box = {}                             # (alias, key) -> (x, y, w, h)
    for i, (alias, cloud, cluster, model, egress) in enumerate(CLOUDS):
        cx = x0 + i * (cw + GAP)
        ix = cx + CP + KP
        c.region(cx, cloud_top, cw, cloud_bot - cloud_top, cloud, "grey", dash=None, sw=1.8, size=15)
        c.region(cx + CP, cl_top, cw - 2 * CP, cl_bot - cl_top, f"{cluster} · ADR 0003", "blue", size=13.5)
        # clients, above the cloud, over the api
        t, s, b, acc, st = cards[alias]["client"]
        cwid = 0.36 * IW
        c.card(ix + 0.08 * IW, top, cwid, t, b, accent=acc, h=hc, size=S)
        box[(alias, "client")] = (ix + 0.08 * IW, top, cwid, hc)
        # model endpoint, in the cloud, outside the cluster
        t, s, b, acc, st = cards[alias]["model"]
        mx = ix + SPAN["model"][0] * IW
        c.card(mx, model_y, cardw("model"), t, b, accent=acc, sub=s, status=st, h=hm, size=S)
        box[(alias, "model")] = (mx, model_y, cardw("model"), hm)
        for row, yy, hh in zip(ROWS, ry, rowh):
            for k in row:
                t, s, b, acc, st = cards[alias][k]
                kx = ix + SPAN[k][0] * IW
                c.card(kx, yy, cardw(k), t, b, accent=acc, sub=s, status=st, h=hh, size=S)
                box[(alias, k)] = (kx, yy, cardw(k), hh)

        def bottom(k):
            bx, by, bw, bh = box[(alias, k)]
            return by + bh

        def topy(k):
            return box[(alias, k)][1]
        # arrows inside one cloud
        xa = ix + 0.425 * IW
        c.arrow([(xa, bottom("client")), (xa, topy("api"))], "brown", label="runs", lpos=0.32)
        xk = ix + 0.22 * IW
        c.arrow([(xk, bottom("api")), (xk, topy("kafka"))], "teal", both=True, label="requests out · events in")
        xw = ix + 0.585 * IW
        c.arrow([(xw, bottom("worker")), (xw, topy("kafka"))], "teal", both=True, label="requests in · events out",
                lpos=0.5)
        xp = ix + 0.87 * IW
        c.arrow([(xp, bottom("worker")), (xp, topy("pg"))], "green", label="checkpoints", lpos=0.5)
        xm = ix + 0.80 * IW
        c.arrow([(xm, topy("worker")), (xm, bottom("model"))], "grey", label="model calls", lpos=0.5)
        c.arrow([(xk, topy("mm2")), (xk, bottom("kafka"))], "violet", label="copies", lpos=0.5)
        c.arrow([(xw, bottom("kafka")), (xw, topy("lis"))], "blue", label="`shared.*`", lpos=0.5)

    # ---- the mesh: six flows through the internet band, source listener -> target MM2 (ADR 0006, ADR 0007)
    band_top = cloud_bot + 40
    flows = [("aws", "gcp"), ("gcp", "aws"), ("gcp", "azure"), ("azure", "gcp"), ("aws", "azure"), ("azure", "aws")]
    lane0, lead = band_top + 52, 40
    band_bot = lane0 + (len(flows) - 1) * lead + 40
    c.region(x0, band_top, x1 - x0, band_bot - band_top,
             "Public internet · TLS with client certificates · ADR 0007", "red", size=14, edge="bottom")
    out_x = {}
    in_x = {}
    for alias in ALIASES:
        lx, _, lw, _ = box[(alias, "lis")]
        mx, _, mw, _ = box[(alias, "mm2")]
        o1, o2 = others(alias)
        out_x[(alias, o1)], out_x[(alias, o2)] = lx + 0.30 * lw, lx + 0.75 * lw
        in_x[(o1, alias)], in_x[(o2, alias)] = mx + 0.78 * mw, mx + 0.42 * mw
    for i, (src, dst) in enumerate(flows):
        ly = lane0 + i * lead
        sx = out_x[(src, dst)]
        tx = in_x[(src, dst)]
        sy = box[(src, "lis")][1] + box[(src, "lis")][3]
        ty = box[(dst, "mm2")][1] + box[(dst, "mm2")][3]
        pts = [(sx, sy), (sx, ly), (tx, ly), (tx, ty)]
        span = abs(tx - sx)
        c.arrow(pts, "violet", sw=2.2,
                label=f"{src} `shared.*` → {dst}, as `{src}.shared.*`",
                lpos=(abs(ly - sy) + span * 0.5) / (abs(ly - sy) + span + abs(ty - ly)))

    # ---- legend and the rules that make the mesh safe
    y = band_bot + 44
    y += c.legend(x0, y, [("box", "blue", "Kafka"), ("box", "teal", "the agents"), ("box", "green", "agent state"),
                          ("box", "violet", "MirrorMaker 2"), ("box", "red", "the internet boundary"),
                          ("box", "grey", "cloud service"), ("box", "brown", "clients"),
                          ("arrow", "violet", "one MM2 flow, source to target")]) + 30
    notes = [
        ("Topics · ADR 0005", ["`local.*` never leaves its cloud; `shared.*` goes to the other two",
                               "names are `<class>.<domain>.<entity>.v<N>`, validated by schema",
                               "copies are named `<source>.shared.*` and only MM2 writes them"], "blue", "accepted"),
        ("Mesh · ADR 0006", ["MM2 runs at the target: consume remote, produce local",
                             "filter `shared\\..*` matches whole names, so a copy is never copied again",
                             "consumer group ids start with the cloud, e.g. `aws.agents.read-model`",
                             "at least once; consumers drop duplicate event ids"], "violet", "accepted"),
        ("Trust · ADR 0007", ["each cluster keeps its own Strimzi CAs",
                              "the target stores the source's CA and its `mm2-<target>` certificate",
                              "`sync-mm2-certs.sh` copies them after every renewal"], "red", "accepted"),
    ]
    nw = (x1 - x0 - 2 * 24) / 3
    nh = max(c.card(0, 0, nw, t, b, draw=False, size=S, status=st) for t, b, _, st in notes)
    for i, (t, b, acc, st) in enumerate(notes):
        c.card(x0 + i * (nw + 24), y, nw, t, b, accent=acc, status=st, h=nh, size=S)
    return c
