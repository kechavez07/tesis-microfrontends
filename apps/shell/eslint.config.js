import js from '@eslint/js';
import prettier from 'eslint-config-prettier';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['dist', 'coverage'] },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      ...tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
    ],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: { 'react-refresh': reactRefresh },
    rules: {
      'react-refresh/only-export-components': ['error', { allowConstantExport: true }],
      // style-src 'unsafe-inline' is an accepted risk (ADR-0015): never insert unsanitized HTML.
      // react/no-danger would need eslint-plugin-react, which does not support ESLint 10.
      'no-restricted-syntax': [
        'error',
        ...[
          "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          "Property[key.name='dangerouslySetInnerHTML']",
          "Property[key.value='dangerouslySetInnerHTML']",
          // Writing the DOM sinks, by dot or bracket access or through Object.assign.
          'AssignmentExpression[left.property.name=/^(inner|outer)HTML$/]',
          'AssignmentExpression[left.property.value=/^(inner|outer)HTML$/]',
          'ObjectExpression > Property[key.name=/^(inner|outer)HTML$/]',
          "CallExpression[callee.property.name='insertAdjacentHTML']",
          "CallExpression[callee.property.value='insertAdjacentHTML']",
          "CallExpression[callee.object.name='document'][callee.property.name=/^write(ln)?$/]",
          "CallExpression[callee.object.property.name='document'][callee.property.name=/^write(ln)?$/]",
        ].map((selector) => ({ selector, message: 'Unsanitized HTML is forbidden (ADR-0015).' })),
      ],
    },
  },
  prettier,
);
