import {
  ApplicationConfig,
  provideBrowserGlobalErrorListeners,
  provideZonelessChangeDetection,
} from "@angular/core";

import { provideRouter } from "@angular/router";

import { provideHttpClient, withInterceptors } from "@angular/common/http";

import { apiTokenInterceptor } from "./api-config";

import { routes } from "./app.routes";

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideZonelessChangeDetection(),
    provideRouter(routes),
    provideHttpClient(withInterceptors([apiTokenInterceptor])),
  ],
};
