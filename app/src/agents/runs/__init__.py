"""runs: the api and the worker around the graph, in one process (ADR 0009,
0044).

  events.py     a run's events, as CloudEvents checked against their schemas
  readmodel.py  the events of every run, as the api reads them
  access.py     run tokens, and the counts admission is given
  worker.py     takes run requests from the queue and runs the graph
  packs.py      the download packs asked for, and where they are kept
  exporter.py   builds the packs
  retention.py  deletes runs older than the retention period
  api.py        the HTTP interface: runs, their events, their threads
  serve.py      the whole app on one machine: python -m agents serve

In the clouds the api and the worker are two roles of one image, joined by
Kafka topics, and the read model is a Postgres table. On one machine the
topics are queues in memory and the read model is a dict. The code on either
side of them is the same.
"""
