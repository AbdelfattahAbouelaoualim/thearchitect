# The Architect

## About

The Architect is a professional blog dedicated to modern architecture for cloud, data, and artificial intelligence.

This site shares in-depth knowledge, analysis, and best practices in the following areas:
- Cloud architecture and infrastructure
- Data engineering and strategy
- Artificial intelligence and machine learning solutions
- DevOps and continuous integration practices

## Publishing an article

- One article per day at most: every post in `_posts/` needs its own `date:`. Spread new articles a few days apart instead of publishing a batch on one day. The build fails if two articles share a date.
- The date must not be earlier than the facts the article cites.
- Do not rename an existing post file: its name is part of the URL. Change only the `date:` key.
- Add the cover motif to `scripts/make_covers.py`, then run `python3 scripts/make_covers.py`.
