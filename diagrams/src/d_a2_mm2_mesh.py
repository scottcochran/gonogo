"""A2 · The MirrorMaker 2 mesh: one flow from the inside, and the rules that keep six flows from looping.

Drawn from ADR 0006 (the mesh) and ADR 0007 (connectivity and trust), with ADR 0005 for topic classes. The tables
are ADR 0006's, drawn whole. Topic names in the filter table are illustrative; the rule is ADR 0006's."""
from lib import Canvas, text_width

ID, SLUG = "A2", "mm2-mesh"

W = 2400
S = 14
GAP = 24


def row_cards(c, x, y, w, gap, specs, size=S):
    """A row of cards of equal height, measured over every card in the row. specs: (title, body, accent, kwargs)."""
    n = len(specs)
    cw = (w - (n - 1) * gap) / n
    h = max(c.card(0, 0, cw, t, b, draw=False, size=size, status=k.get("status"), sub=k.get("sub"))
            for t, b, _, k in specs)
    for i, (t, b, acc, k) in enumerate(specs):
        c.card(x + i * (cw + gap), y, cw, t, b, accent=acc, h=h, size=size, **k)
    return h


def band(c, x, y, title, accent="ink", status=None):
    c.text(x, y + 22, title, 22, accent, bold=True)
    if status:
        c.status(x + text_width(title, 22, True) + 20, y + 4, status)
    return y + 54


def status_strip(c, x0, y, items):
    c.text(x0, y + 15, "Status", 15, "faint", bold=True)
    px = x0 + 80
    for lab, key in items:
        c.text(px, y + 15, lab, 13.5, "ink", bold=True)
        px += text_width(lab, 13.5, True) + 8
        px += c.status(px, y, key) + 30
    return y + 40


def build():
    c = Canvas(ID, "The MirrorMaker 2 mesh: one flow from the inside, and the rules that stop six flows looping",
               "Each cloud runs one `KafkaMirrorMaker2` next to its own Kafka. It pulls `shared.*` from the other two "
               "clouds and writes them locally with the source's name as a prefix. Below: what one flow, gcp to aws, "
               "reads and writes; then ADR 0006's placement and settings tables in full, the filter, the group-id rule, "
               "and the alternatives it rejected.",
               W, sources="ADR 0006 (Decision, Consequences, Decided against, Open questions); ADR 0007 (Decision: "
                          "listener, authentication, trust); ADR 0005 (topic classes). Kafka KIP-382, KIP-545, KIP-716, "
                          "KIP-618 as cited by ADR 0006.")
    x0, x1 = c.x0, c.x1
    y = status_strip(c, x0, c.y, [("ADR 0005, 0006, 0007", "accepted"), ("Exactly-once (KIP-618)", "open"),
                                  ("The mesh", "notbuilt")])
    y += 6

    # ------------------------------------------------------------------ the picture: one flow, gcp -> aws
    y = band(c, x0, y, "Inside one flow: gcp to aws", "violet", "accepted")
    colw = 560
    netw = 250
    mmw = 600
    xs = x0 + 22                                   # source column (in the gcp region)
    xn = x0 + 22 + colw + 40                       # internet region
    xm = xn + netw + 40 + 22                       # MM2 column (in the aws region)
    xt = xm + mmw + 70                             # target Kafka column (in the aws region)
    tw = x1 - 22 - xt

    rows = [
        # source card, connector card, target card
        (("`shared.agent.run-events.v1`", "gcp's own shared topic, keyed by thread id",
          ["matches `shared\\..*`: copied"], "blue"),
         ("MirrorSourceConnector", "records and topic configs",
          ["reads each partition directly; its position is kept in the target's Connect offsets topic, so it needs "
           "no consumer group on gcp", "`tasks.max` 2"], "violet"),
         ("`gcp.shared.agent.run-events.v1`", "a copy; only MM2 writes it",
          ["same partitions and keys; order kept per partition", "retention and cleanup synced from the source",
           "offset-sync records go to a topic here (`offset-syncs.topic.location=target`)"], "violet")),
        (("Consumer groups `gcp.*`", "committed offsets on gcp",
          ["for example `gcp.agents.read-model`", "read with Describe on the `gcp.` group prefix"], "blue"),
         ("MirrorCheckpointConnector", "group offsets, translated",
          ["`groupsPattern` `(aws|gcp|azure)\\..*`", "`sync.group.offsets.enabled`"], "violet"),
         ("`gcp.checkpoints.internal` and idle `gcp.*` groups", "",
          ["translated offsets, so a `gcp.*` group can resume here after a deliberate failover",
           "written into a group only while it is idle here"], "violet")),
        (None,
         ("MirrorHeartbeatConnector", "liveness",
          ["emits to `heartbeats` in aws"], "violet"),
         ("`heartbeats`", "copied by every flow out of aws, whatever the filter",
          ["reaches gcp and azure as `aws.heartbeats`, then the third cloud as `gcp.aws.heartbeats` and "
           "`azure.aws.heartbeats`: each path shows", "never back to aws: MM2's cycle check stops it"],
          "violet")),
        (("Not read: `local.*`, `aws.shared.*`, `azure.shared.*`", "the filter matches whole names",
          ["`local.*` never leaves gcp", "copies held in gcp are never copied again, so there is no "
           "`gcp.aws.shared.*` anywhere"], "red"),
         None,
         ("Connect's own topics", "configs, offsets, status of the aws MM2",
          ["all in aws, the target; nothing is written to gcp"], "grey")),
    ]
    heights = []
    for sc, mc, tc in rows:
        hs = [c.card(0, 0, w, t, b, draw=False, size=S, sub=sb or None)
              for spec, w in ((sc, colw), (mc, mmw), (tc, tw)) if spec for (t, sb, b, _) in [spec]]
        heights.append(max(hs))
    # security header cards, one over the source column and one over the MM2 column
    sec_src = ("External listener :9094 on gcp · ADR 0007",
               ["`loadBalancerSourceRanges`: aws and azure egress IPs only",
                "`KafkaUser mm2-aws`, client certificate from gcp's clients CA, read-only ACLs: Read, Describe, "
                "DescribeConfigs on prefix `shared.`; Read on heartbeats; Describe on groups `gcp.`; Describe on the "
                "cluster"], "red")
    sec_mm = ("`KafkaMirrorMaker2` in aws · target aws",
              ["Connect cluster on aws's internal TLS listener, as a local `KafkaUser` that writes the copies",
               "trusts gcp's cluster CA and presents `mm2-aws`, both copied by `sync-mm2-certs.sh gcp aws` into "
               "aws's secret store, then External Secrets",
               "connects out through aws's NAT gateway Elastic IP"], "violet")
    hsec = max(c.card(0, 0, colw, sec_src[0], sec_src[1], draw=False, size=S),
               c.card(0, 0, mmw, sec_mm[0], sec_mm[1], draw=False, size=S))
    region_top = y + 14
    yy = region_top + 34
    c.card(xs, yy, colw, sec_src[0], sec_src[1], accent=sec_src[2], h=hsec, size=S)
    c.card(xm, yy, mmw, sec_mm[0], sec_mm[1], accent=sec_mm[2], h=hsec, size=S)
    yy += hsec + 40
    ry = []
    for h in heights:
        ry.append(yy)
        yy += h + 30
    region_bot = yy + 4
    c.region(x0, region_top, colw + 44, region_bot - region_top, "gcp cluster · source", "blue")
    c.region(xn, region_top, netw, region_bot - region_top, "Public internet", "red", tint=True)
    c.region(xm - 22, region_top, x1 - (xm - 22), region_bot - region_top, "aws cluster · target", "blue")
    c.para(xn + 18, region_top + 40, netw - 36,
           "TLS to gcp's bootstrap and broker load balancers, authenticated as `mm2-aws`. Allowed only from aws's "
           "egress IP.", 13.5, "red")
    for (sc, mc, tc), ty, h in zip(rows, ry, heights):
        for spec, x, w in ((sc, xs, colw), (mc, xm, mmw), (tc, xt, tw)):
            if spec:
                t, sb, b, acc = spec
                c.card(x, ty, w, t, b, accent=acc, sub=sb or None, h=h, size=S,
                       dash="6 4" if acc == "red" else None)
        mid = ty + 34
        if sc and mc:
            c.arrow([(xs + colw, mid), (xm, mid)], "violet", sw=2.2, label="read over mTLS", lpos=0.5)
        if mc and tc:
            c.arrow([(xm + mmw, mid), (xt, mid)], "violet", sw=2.2, label="write", lpos=0.5)
    y = region_bot + 50

    # ------------------------------------------------------------------ placement table (ADR 0006, whole)
    y = band(c, x0, y, "Placement: consume remote, produce local · three deployments, six flows", "violet", "accepted")
    tw_ = x1 - x0
    y += c.table(x0, y, [("MM2 in", 0.12 * tw_, {"bold": True}), ("Target", 0.12 * tw_),
                         ("Mirrors from", 0.26 * tw_), ("Creates in the local cluster", 0.50 * tw_)],
                 [["aws", "aws", "gcp, azure", "`gcp.shared.*`, `azure.shared.*`"],
                  ["gcp", "gcp", "aws, azure", "`aws.shared.*`, `azure.shared.*`"],
                  ["azure", "azure", "aws, gcp", "`aws.shared.*`, `gcp.shared.*`"]], size=S, accent="violet") + 40

    # ------------------------------------------------------------------ settings table (ADR 0006, whole)
    y = band(c, x0, y, "Connector settings · Kafka MM2 properties, as ADR 0006 sets them", "violet", "accepted")
    settings = [
        ["`replication.factor`", "`3`", "Remote copies are as durable as local topics"],
        ["`offset-syncs.topic.location`", "`target`", "The MM2 user is read-only on the source cluster (ADR 0007), "
                                                       "so MM2 keeps its offset-sync topic in the local cluster"],
        ["`offset-syncs.topic.replication.factor`, `checkpoints.topic.replication.factor`, "
         "`heartbeats.topic.replication.factor`", "`3`", "As above"],
        ["`sync.topic.configs.enabled`", "`true`", "Copies carry the source's retention and cleanup policy"],
        ["`sync.topic.acls.enabled`", "`false`", "ACLs are managed by the Strimzi User Operator, which does not "
                                                 "support ACL sync"],
        ["`refresh.topics.interval.seconds`", "`60`", "New shared topics start flowing within a minute"],
        ["`emit.checkpoints.enabled`, `sync.group.offsets.enabled`", "`true`",
         "A consumer group can move to another cloud and resume from a translated offset"],
        ["`groupsPattern`", "`(aws|gcp|azure)\\..*`", "Only groups named by the cloud-prefix convention are "
                                                       "checkpointed"],
        ["`tasks.max`", "`2` per mirror", "Enough for the sandbox's partition counts"],
    ]
    y += c.table(x0, y, [("Setting", 0.40 * tw_), ("Value", 0.17 * tw_), ("Why", 0.43 * tw_)], settings,
                 size=S, accent="violet") + 40

    # ------------------------------------------------------------------ the filter and the group-id rule
    half = (x1 - x0 - 40) / 2
    yb = band(c, x0, y, "What `shared\\..*` copies (full match)", "blue")
    band(c, x0 + half + 40, y, "Consumer group ids carry the cloud", "teal")
    filt = [
        ["`shared.agent.run-events.v1` in gcp", "Yes", "a shared topic that originates in gcp"],
        ["`local.agent.run-requests.v1` in gcp", "No", "local class (ADR 0005)"],
        ["`aws.shared.agent.run-events.v1` in gcp", "No", "a copy: the name starts `aws.`, so the whole-name "
                                                          "match fails; no multi-hop chain"],
        ["`heartbeats` in gcp", "Yes, always", "MM2 copies heartbeats whatever the filter"],
        ["`gcp.checkpoints.internal` in aws", "No", "internal topic; never matched"],
    ]
    rows_f = [{"cells": r, "accent": "green" if r[1].startswith("Yes") else "red"} for r in filt]
    hf = c.table(x0, yb, [("Topic (illustrative names)", 0.42 * half), ("Copied", 0.16 * half),
                          ("Why", 0.42 * half)], rows_f, size=S, accent="blue")
    gh = row_cards(c, x0 + half + 40, yb, half, GAP, [
        ("Same id in every cloud", ["`agents.read-model` is active in gcp and aws",
                                    "a restart leaves gcp's group idle for a moment",
                                    "MM2 writes aws's translated offsets on `shared.x` into gcp's group on "
                                    "`aws.shared.x`", "[[red|gcp skips events]]"], "red",
         {"sub": "the hazard", "dash": "6 4"}),
        ("`<cloud>.<app>.<purpose>`", ["`aws.agents.read-model`, `gcp.agents.read-model`, ...",
                                       "the group MM2 syncs into the target is one nobody uses",
                                       "until a deliberate failover, when it resumes from translated offsets"],
         "teal", {"sub": "ADR 0006", "status": "accepted"}),
    ])
    y = yb + max(hf, gh) + 40

    # ------------------------------------------------------------------ decided against, open questions
    y = band(c, x0, y, "Decided against · ADR 0006", "grey")
    y += row_cards(c, x0, y, x1 - x0, GAP, [
        ("`IdentityReplicationPolicy`", ["same topic name everywhere", "MM2 can no longer tell a copy from an "
                                         "original: `shared.x` returns to its source", "hides where an event came from"],
         "grey", {}),
        ("Hub and spoke", ["four flows instead of six", "the hub's outage stops all exchange",
                           "spoke to spoke takes two hops and twice the lag"], "grey", {}),
        ("MM2 at the source", ["the producer would cross the internet",
                               "remote clusters would grant write access to a foreign identity"], "grey", {}),
        ("One central MM2", ["one point of failure", "flows between the other two clouds cross the internet twice"],
         "grey", {}),
        ("Cluster Linking, MSK Replicator", ["not available across all three clouds with self-managed Kafka"],
         "grey", {}),
    ], size=13.5) + 40
    y = band(c, x0, y, "Open questions · ADR 0006", "red")
    row_cards(c, x0, y, x1 - x0, GAP, [
        ("Exactly-once (KIP-618)", ["needs `exactly.once.source.support` on the Connect workers and transactional "
                                    "reads by consumers", "not needed while consumers deduplicate by event id"],
         "red", {"status": "open"}),
        ("Group failover", ["if a group never moves between clouds, turn off group offset sync and keep checkpoints "
                            "only"], "red", {"status": "open"}),
    ])
    return c
