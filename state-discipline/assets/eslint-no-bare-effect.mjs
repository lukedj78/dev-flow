// The state-discipline ban on bare `useEffect`, as an ESLint flat-config block.
// Copied into a project by the `state-discipline` skill. In eslint.config.mjs:
//
//   import noBareEffect from "./eslint-no-bare-effect.mjs";
//   export default [ ...existing, ...noBareEffect ];
//
// A local rule rather than `no-restricted-syntax`: flat config replaces a rule's options instead of
// merging them, so a second `no-restricted-syntax` would switch off the one the project already has.
//
// The one legitimate bare effect is a subscription that must follow a changing value (SKILL.md,
// rung 7). Allow it where it is, with its reason:
//   // eslint-disable-next-line state-discipline/no-bare-effect -- reconnects when roomId changes

const MESSAGE =
  "Bare useEffect. Derive it, move it to an event handler, use a key, or use useMountEffect for a one-time " +
  "sync. For a subscription that follows a changing value, disable this line and say why.";

export const rule = {
  meta: { type: "suggestion", schema: [], messages: { bare: MESSAGE } },
  create(context) {
    // Local names `useEffect` was imported under, and the names React itself goes by.
    const effects = new Set();
    const reacts = new Set(["React"]);
    return {
      ImportDeclaration(node) {
        if (node.source.value !== "react") return;
        for (const s of node.specifiers) {
          if (s.type !== "ImportSpecifier") reacts.add(s.local.name);
          else if (s.imported.name === "useEffect") effects.add(s.local.name);
        }
      },
      CallExpression(node) {
        const c = node.callee;
        const bare =
          (c.type === "Identifier" && effects.has(c.name)) ||
          (c.type === "MemberExpression" &&
            c.object.type === "Identifier" &&
            reacts.has(c.object.name) &&
            c.property.type === "Identifier" &&
            c.property.name === "useEffect");
        if (bare) context.report({ node, messageId: "bare" });
      },
    };
  },
};

export default [
  {
    files: ["**/*.{ts,tsx,js,jsx}"],
    // Vendored primitives, the scaffold's theme toggle, and the wrapper the rule sends people to.
    ignores: ["**/components/ui/**", "**/components/theme/**", "**/use-mount-effect.*"],
    plugins: { "state-discipline": { rules: { "no-bare-effect": rule } } },
    rules: { "state-discipline/no-bare-effect": "error" },
  },
];
