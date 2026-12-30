# Writing the cases

```markdown
### pay-declined-card — a declined card does not lose the cart

- **Must:** yes
- **From:** #31, US-4
- **Area:** checkout, cart
- **Given:** a customer with two products in the cart, phone, the payment provider's declined test card
- **Steps:**
  1. Open the cart and go to the payment
  2. Pay with the declined card
- **Expected:** a message says that the payment did not go through; after a reload the cart still holds two products and
  there is no order
```

The labels stay in English, because `book.py` reads them. The rest is in the project's language.

- **The id never changes**: the bug's key comes from it, so the same failure finds the same issue next time.
- **From** repeats the reference exactly as *Contents* writes it (`#31`, `SHOP-31`, `US-4`), separated by commas.
- **Area** is where in the app, with the project's own names (`meta.json#scrum.areas`): it is what lets one part be tried
  alone. A critical path names every area it goes through; one that names none is run with all of them. No list in the
  project: leave the line out.
- **Steps** are what a customer does, with no selector and no internal address. How to drive this app is in the
  `verify-<app>` manual, and it would be written twice.
- **Given** can be prepared by whoever has only the app and the test database: "a discount that expired half an hour ago" says
  how to get one (apply it while it is valid, then bring its date back).
- **Expected** can be seen and has one reading: what is on the screen, and what is still true after a reload. "It works"
  is not a result. An amount is written as a number, worked out from the requirement.
- **A file and a page do not answer alike**: a download that must not exist may be an empty 404, with no page of the app. Say which
  answer is enough. A file's case also says its language, its columns and its decimal mark.
- "A message" says whose: the app's own words, or the browser's bubble too, which changes with browser and language.
- **A limit is tested at the limit**: "from €50 up" needs a case at exactly 50. Written once as "from" and once as "over", it is
  two requirements: ask which.
- One case, one reason to fail. Two *and then* in the title are two cases.

## Which ones

For each line of *Contents*, ask these and keep what can really happen:

| | |
|---|---|
| **It works** | the journey of the story, to the end, with a reload |
| **It is refused** | wrong data, a declined card, an expired link, a product that is gone |
| **It is empty, or at the limit** | no results, one, the maximum; the longest name (`write-tests/references/worst-case-data.md`). **The maximum goes to the end of the journey**: the fullest cart is paid, not only shown |
| **It is interrupted** | back button, reload in the middle, double tap, two tabs, a slow network |
| **Someone else** | another role, another customer's address pasted in, signed out |
| **By the other door** | who registers instead of signing in, who arrives from a link: do they end where the others end? |
| **Another device** | a small phone, the other language up to signing out, the keyboard only |
| **An agent**, only where the pages can be used by one | it buys, and the person has the last word: `agent-bridge.md` says how to tell and gives the case |
| **A bug that was fixed** | the steps of its issue, and its closest neighbour |

Two to five cases for a story are normal; one is enough for a small change. A book that takes a day is a book nobody runs.

**`Must: yes`** when the version cannot go out if it fails: money, sign-in, data, and the reason the product exists. In
`product.md` keep the critical paths under about fifteen. This is not the severity of a bug, which only the triage gives.

**Do not write** what an automated test in CI already proves, unless it is a critical path, nor what another check covers:
accessibility and UI quality (`shadscan`), vulnerabilities (`app-security`), legal texts (`compliance-audit`).

**`not tested: <why>`** is an honest answer for what a customer cannot see (`#40 — new logger · not tested: nothing visible`).
It is repeated by `ready`, so it reaches the user. "No time" is a reason too: they decide.
