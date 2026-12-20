// typescript-eslint's TypeScript program cannot resolve `.vue` files (only
// vue-tsc can), so without this declaration every `.vue` import is
// error-typed there and trips the no-unsafe-* rules. vue-tsc resolves real
// `.vue` files before falling back to wildcard declarations, so type checking
// still uses each component's actual types.
declare module "*.vue" {
  import type { Component } from "vue";

  const component: Component;
  export default component;
}
