import { Component } from '@angular/core';
import { Routes } from '@angular/router';
import { LibraryPage } from './library-page';

/** Shown on URLs owned by the shell or by another module. */
@Component({ selector: 'app-empty-page', template: '' })
export class EmptyPage {}

// Declared from `/` because the history is shared with the shell (ADR-0015).
export const routes: Routes = [
  { path: 'biblioteca', children: [{ path: '**', component: LibraryPage }] },
  { path: '**', component: EmptyPage },
];
