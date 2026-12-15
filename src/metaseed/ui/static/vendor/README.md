# Vendored libraries

The web interface serves these files itself rather than from a CDN (#724): a file changed at the CDN cannot run in the page, the interface works without network access, and a `script-src 'self'` policy admits it.

| File | Library | Version | Licence | SHA-256 |
|---|---|---|---|---|
| `htmx.min.js` | [htmx](https://htmx.org) | 1.9.12 (`dist/htmx.min.js` of the npm package `htmx.org`) | 0BSD | `449317ade7881e949510db614991e195c3a099c4c791c24dacec55f9f4a2a452` |
| `vis-network.min.js` | [vis-network](https://visjs.github.io/vis-network/) | 9.1.9 (`standalone/umd/vis-network.min.js` of the npm package `vis-network`) | Apache-2.0 or MIT, notice in the file's header | `f53f833ddb9bf97efe856bb0637d4fe88f39e39999c7e94a4b8afc8de8a1a2e5` |

Both are the files metaseed-hub already serves. To upgrade one, replace the file with the release's file from the npm package, update its row, and bump the `?v=` on the templates' `<script>` tags.
