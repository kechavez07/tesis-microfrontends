// @vitest-environment node
import { ESLint } from 'eslint';
import { describe, expect, it } from 'vitest';

async function rules(code: string) {
  const eslint = new ESLint();
  const [result] = await eslint.lintText(code, { filePath: 'src/Probe.tsx' });
  return result?.messages.map((message) => message.ruleId);
}

// Mitigation for style-src 'unsafe-inline' (ADR-0015): no unsanitized HTML in the shell.
describe('lint: HTML sin sanear', () => {
  it.each([
    'export const A = () => <div dangerouslySetInnerHTML={{ __html: "x" }} />;\n',
    'export const props = { dangerouslySetInnerHTML: { __html: "x" } };\n',
    'export const props = { "dangerouslySetInnerHTML": { __html: "x" } };\n',
  ])('rechaza %s', async (code) => {
    await expect(rules(code)).resolves.toContain('no-restricted-syntax');
  });

  it('acepta JSX normal', async () => {
    await expect(rules('export const A = () => <div>x</div>;\n')).resolves.toEqual([]);
  });
});
