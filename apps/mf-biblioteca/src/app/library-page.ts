import { ChangeDetectorRef, Component, DestroyRef, inject, signal } from '@angular/core';
import { shell } from './shell';

@Component({
  selector: 'app-library-page',
  templateUrl: './library-page.html',
})
export class LibraryPage {
  private readonly api = shell();
  protected readonly session = signal(this.api?.getSession() ?? null);

  constructor() {
    const view = inject(ChangeDetectorRef);
    const unsubscribe = this.api?.onSessionEvent(() => {
      this.session.set(this.api?.getSession() ?? null);
      // Synchronous: the shell navigates to /sso right after notifying (FE-016).
      view.detectChanges();
    });
    inject(DestroyRef).onDestroy(() => unsubscribe?.());
  }
}
