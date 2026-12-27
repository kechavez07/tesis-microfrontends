import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import type { OperationVariables, TypedDocumentNode } from '@apollo/client';
import { Apollo } from 'apollo-angular';
import {
  catchError,
  EMPTY,
  filter,
  map,
  Subject,
  switchMap,
  take,
  takeUntil,
  type Observable,
} from 'rxjs';
import { errorMessage } from './library-errors';
import {
  CancelarReservaDocument,
  LibrosDocument,
  MisReservasDocument,
  ReservarDocument,
  type LibrosQuery,
  type MisReservasQuery,
} from './graphql/biblioteca.generated';
import { shell } from './shell';

/** Maximum allowed by the contract; the fixed catalogue fits in one page. */
const LIMIT = 50;

@Component({
  selector: 'app-library-page',
  imports: [DatePipe],
  templateUrl: './library-page.html',
})
export class LibraryPage {
  private readonly api = shell();
  private readonly apollo = inject(Apollo);
  protected readonly session = signal(this.api?.getSession() ?? null);
  protected readonly books = signal<LibrosQuery['libros']['elementos'] | null>(null);
  protected readonly reservations = signal<MisReservasQuery['misReservas'] | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly pending = signal(false);
  private term: string | null = null;
  /** `false` cancels the request in flight without sending another one. */
  private readonly booksRequest = new Subject<boolean>();
  private readonly reservationsRequest = new Subject<boolean>();
  private readonly ended = new Subject<void>();

  constructor() {
    // switchMap drops the previous request, so a late answer never overwrites a newer one.
    this.booksRequest
      .pipe(
        switchMap((wanted) => (wanted ? this.queryBooks() : EMPTY)),
        takeUntilDestroyed(),
      )
      .subscribe((books) => this.books.set(books));
    this.reservationsRequest
      .pipe(
        switchMap((wanted) => (wanted ? this.queryReservations() : EMPTY)),
        takeUntilDestroyed(),
      )
      .subscribe((reservations) => this.reservations.set(reservations));

    const view = inject(ChangeDetectorRef);
    const unsubscribe = this.api?.onSessionEvent(() => {
      this.session.set(this.api?.getSession() ?? null);
      if (this.session()) this.load();
      else this.clear();
      // Synchronous: the shell navigates to /sso right after notifying (FE-016).
      view.detectChanges();
    });
    inject(DestroyRef).onDestroy(() => unsubscribe?.());
    if (this.session()) this.load();
  }

  protected search(value: string): void {
    this.term = value.trim() || null;
    this.error.set(null);
    this.booksRequest.next(true);
  }

  protected reserve(codigoLibro: string): void {
    this.change(
      this.apollo.mutate({
        mutation: ReservarDocument,
        variables: { codigoLibro },
        fetchPolicy: 'no-cache',
      }),
    );
  }

  protected cancel(id: string): void {
    this.change(
      this.apollo.mutate({
        mutation: CancelarReservaDocument,
        variables: { id },
        fetchPolicy: 'no-cache',
      }),
    );
  }

  private change(mutation: Observable<unknown>): void {
    this.pending.set(true);
    this.error.set(null);
    mutation.pipe(takeUntil(this.ended)).subscribe({
      next: () => this.settle(),
      error: (error: unknown) => this.settle(errorMessage(error)),
    });
  }

  /** Reloads after a failure too: a rejection means the shown data is stale. */
  private settle(error: string | null = null): void {
    this.pending.set(false);
    this.error.set(error);
    this.load();
  }

  private load(): void {
    this.booksRequest.next(true);
    this.reservationsRequest.next(true);
  }

  /** Nothing of the previous user survives the session: requests, state or cache. */
  private clear(): void {
    this.ended.next();
    this.booksRequest.next(false);
    this.reservationsRequest.next(false);
    this.term = null;
    this.books.set(null);
    this.reservations.set(null);
    this.pending.set(false);
    this.error.set(null);
    // Not clearStore(): it runs later and would also cancel the requests of a new session.
    void this.apollo.client.cache.reset();
  }

  private queryBooks(): Observable<LibrosQuery['libros']['elementos']> {
    const variables = { busqueda: this.term, limite: LIMIT };
    return this.fetch(LibrosDocument, variables).pipe(map((data) => data.libros.elementos));
  }

  private queryReservations(): Observable<MisReservasQuery['misReservas']> {
    return this.fetch(MisReservasDocument, { limite: LIMIT }).pipe(map((data) => data.misReservas));
  }

  /**
   * One fresh answer. `watchQuery` because unsubscribing aborts the HTTP request; `query` does not,
   * and a late answer would be written to the cache after it was cleared.
   */
  private fetch<T, V extends OperationVariables>(
    query: TypedDocumentNode<T, V>,
    variables: V,
  ): Observable<T> {
    return this.apollo
      .watchQuery<T, V>({ query, variables, fetchPolicy: 'network-only' })
      .valueChanges.pipe(
        filter((result) => !result.loading),
        take(1),
        map((result) => {
          if (result.error) throw result.error;
          return result.data as T;
        }),
        catchError((error: unknown) => {
          this.error.set(errorMessage(error));
          return EMPTY;
        }),
      );
  }
}
