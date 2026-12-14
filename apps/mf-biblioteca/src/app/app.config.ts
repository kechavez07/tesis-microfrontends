import { APP_BASE_HREF } from '@angular/common';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { ApplicationConfig, inject } from '@angular/core';
import { provideRouter } from '@angular/router';
import { InMemoryCache } from '@apollo/client';
import { provideApollo } from 'apollo-angular';
import { HttpLink } from 'apollo-angular/http';
import { routes } from './app.routes';
import { sessionInterceptor } from './session.interceptor';

export const appConfig: ApplicationConfig = {
  providers: [
    provideRouter(routes),
    { provide: APP_BASE_HREF, useValue: '/' },
    provideHttpClient(withInterceptors([sessionInterceptor])),
    // Goes through HttpClient, so the session interceptor covers every operation (R3).
    provideApollo(() => ({
      link: inject(HttpLink).create({ uri: '/graphql/biblioteca' }),
      cache: new InMemoryCache({ typePolicies: { Libro: { keyFields: ['codigo'] } } }),
      devtools: { enabled: false },
    })),
  ],
};
