import { Component, ViewEncapsulation, inject } from '@angular/core';
import { Router, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet],
  template: '<router-outlet />',
  encapsulation: ViewEncapsulation.ShadowDom,
})
export class App {
  constructor() {
    // No root component is bootstrapped, so the router is not started by Angular.
    inject(Router).initialNavigation();
  }
}
