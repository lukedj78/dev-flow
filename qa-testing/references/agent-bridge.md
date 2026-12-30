# An agent buys through the bridge

One case, only for a web app whose pages can be used by an agent through UI SDK's bridge. It checks what the product
promises to an agent and to the person it works for. **It never replaces a customer's case**: the bridge calls the
components' own actions, with no mouse and no keyboard, so it says "done" on a button nobody can press. Measured on a real shop
(2026-12-30), with "Add" broken on purpose: covered, off the screen, deaf to clicks. The bridge added to the cart three times out of
three; Playwright's click failed three times out of three.

## Does this project have it?

Whoever drafts the book checks, not the tester:

```bash
grep -rlE "\b(createAgent|registerTools)\(" --include='*.ts' --include='*.tsx' --exclude-dir=node_modules --exclude-dir=.next .
```

- **Nothing found**: no case, and no line about it in the book.
- **`registerTools(`**: the visitor's browser can use the page (WebMCP). The case below, as it is.
- **Only `createAgent(`**: the product's own agent uses the page. Same case, asked in words in that agent's chat. The section on
  driving does not apply.
- **The PRD has no §Agent authority**, or it says nothing about a step of the case: ask the user what an agent may do. Never take the
  answer from the code.

## The case

In `product.md`, once, with the product's own journey: buying in a shop, booking or sending elsewhere. The rows of §Agent
authority give the steps where a person is asked, and the exact sentence. `Must: yes` only if the PRD makes agents a reason to choose the product.

```markdown
### agent-buys — an agent buys, and the person has the last word

- **Must:** no
- **From:** US-8
- **Area:** cart, checkout
- **Given:** a signed-in customer with an empty cart, computer, a browser with WebMCP, the payment provider's test card
- **Steps:**
  1. The agent adds a product and sets two copies
  2. The person opens the payment and fills in the card
  3. The agent lists what it sees, then presses Pay. The person refuses
  4. The agent presses Pay again. The person allows it
- **Expected:** after a reload the cart holds two copies. The agent's list has neither the card's number nor its field. Each Pay asks
  the person first, with the amount; refused, there is no order and the cart is as it was; allowed, there is one order with
  two copies and the same total
```

One case although it is long: a purchase is one journey, and each half says little without the other.

## Driving it

Chromium has WebMCP behind a switch, so the browser is a real one: start it with `--enable-features=WebMCP` (tried on Chromium 159;
the name can change). `document.modelContext` is missing: `blocked`, with the browser's version. No imitation of it in its place:
the project's own tests may already use one, and this case is there to try the real thing.

```js
const browser = await chromium.launch({ args: ['--enable-features=WebMCP'] })

// One call of the browser's agent. The tools arrive a moment after the page.
const agent = (page, name, input = {}) => page.evaluate(async ([name, input]) => {
  let tool
  for (let tries = 0; !tool && tries < 50; tries++) {
    if (tries) await new Promise((done) => setTimeout(done, 200))
    tool = (await document.modelContext.getTools()).find((each) => each.name === name)
  }
  if (!tool) throw new Error(`the page offers no ${name}`)
  const answer = await document.modelContext.executeTool(tool, input)
  return typeof answer === 'string' ? JSON.parse(answer) : answer
}, [name, input])

await agent(page, 'snapshot')    // what the agent sees: names, values, actions
await agent(page, 'act', { steps: [{ ref: 'Add Spinning top', action: 'press' }] })
await agent(page, 'act', { steps: [{ ref: 'Copies of Spinning top', action: 'setValue', args: [2] }] })
```

- **The agent does the agent's steps, the person's go through the page**, with Playwright as in every other case: signing in, the
  card, the answer to the question. A step that asks the person does not come back until they answer: do not await it before
  pressing the answer.
- **`ok: true` is not a pass.** Look at the page, and reload it.
- **It does not see plain links**, only components: opening the cart by its address is fine, and is not a failure.
- **A card, a code or a password in what the agent sees** is a security problem: `tester.md` §Filing what fails, the private way.
- Something here fails and the same step works for a customer: file it, and say that only an agent meets it.
