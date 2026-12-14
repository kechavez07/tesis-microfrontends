import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Apollo } from 'apollo-angular';
import { appConfig } from './app.config';

describe('appConfig', () => {
  it('keeps the Apollo devtools disabled', () => {
    TestBed.configureTestingModule({
      providers: [...appConfig.providers, provideHttpClientTesting()],
    });

    expect(TestBed.inject(Apollo).client.devtoolsConfig.enabled).toBe(false);
  });
});
