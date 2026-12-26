// @vitest-environment node
import { ESLint } from 'eslint';
import { describe, expect, it } from 'vitest';

async function rules(code: string) {
  const eslint = new ESLint();
  const [result] = await eslint.lintText(code, { filePath: 'src/Probe.tsx' });
  return result?.messages.map((message) => message.ruleId);
}

// Mitigation for style-src 'unsafe-inline' (ADR-0015): no unsanitized HTML in the module.
// The first call loads the whole ESLint configuration, which can exceed the default 5 s.
describe('lint: unsanitized HTML', { timeout: 30_000 }, () => {
  it.each([
    'export const A = () => <div dangerouslySetInnerHTML={{ __html: "x" }} />;\n',
    'export const props = { dangerouslySetInnerHTML: { __html: "x" } };\n',
    'export const props = { "dangerouslySetInnerHTML": { __html: "x" } };\n',
    'export const f = (el: Element) => { el.innerHTML = "x"; };\n',
    'export const f = (el: Element) => { el["innerHTML"] += "x"; };\n',
    'export const f = (el: Element) => { el.outerHTML = "x"; };\n',
    'export const f = (el: Element) => { Object.assign(el, { innerHTML: "x" }); };\n',
    'export const f = (el: Element) => { el.insertAdjacentHTML("beforeend", "x"); };\n',
    'export const f = (el: Element) => { el["insertAdjacentHTML"]("beforeend", "x"); };\n',
    'export const f = () => { document.write("x"); };\n',
    'export const f = () => { window.document.writeln("x"); };\n',
  ])('rejects %s', async (code) => {
    await expect(rules(code)).resolves.toContain('no-restricted-syntax');
  });

  it.each([
    'export const A = () => <div>x</div>;\n',
    'export const f = (el: Element) => el.innerHTML;\n',
    'export const f = (el: Element) => { el.textContent = "x"; };\n',
    'export const f = (log: { write(text: string): void }) => log.write("x");\n',
  ])('accepts %s', async (code) => {
    await expect(rules(code)).resolves.toEqual([]);
  });
});
