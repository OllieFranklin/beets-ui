import "./theme.css";

import { VueQueryPlugin } from "@tanstack/vue-query";
import { createApp } from "vue";
import { createRouter, createWebHistory } from "vue-router";
import { routes } from "vue-router/auto-routes";

import App from "./App.vue";
import { createQueryClient } from "./queries/client";

// Routes come from the files in src/pages/ (see engineering/frontend.md).
const router = createRouter({ history: createWebHistory(), routes });

createApp(App).use(router).use(VueQueryPlugin, { queryClient: createQueryClient() }).mount("#app");
