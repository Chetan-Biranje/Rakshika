# Tapline research

Install Universal-OS with `python -m pip install -e .` and set `TAPLINE_API_KEY` in
your shell or secret manager. Search with `uos tapline-search brave "your query"`
or `uos tapline-search bing "your query"`. Results are printed as JSON. Queries
are sent to Tapline, so use public research terms and keep internal data out.

| Engine | Endpoint | Listed credits per request |
| --- | --- | ---: |
| Brave | `GET https://api.tapline.sh/v1/brave-search/search` | 5 |
| Bing | `GET https://api.tapline.sh/v1/bing/search` | 4 |

Check the [Tapline API docs](https://tapline.sh/docs) for current pricing. The CLI
requests one page at a time. It does not retry or advance to another page.

## n8n setup

Use an HTTP Request node with method GET and one endpoint from the table.
Set the `query` query parameter to the public search text. Create an n8n Header
Auth credential with header name `X-API-Key` and your Tapline key as its value.
Select that credential in the node. For a second search engine, add a second
node and select the same credential. Run the workflow manually to validate
the response before adding a schedule or downstream storage.

## Rakshika web workspace

Configure `TAPLINE_API_KEY` on the API server. Sign in through the workspace console in the same tab, open the research workspace, and search under Sources. Searches require the existing `projects:manage` permission. A search consumes credits. Only the query and selected search engine are sent to Tapline. The browser receives result titles and URLs.
