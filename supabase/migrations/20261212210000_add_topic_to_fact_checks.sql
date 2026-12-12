alter table public.fact_checks
    add column topic text not null default 'none' check (
        topic in (
            'health', 'nutrition', 'politics', 'economy', 'climate', 'immigration', 'society',
            'technology', 'sports', 'other', 'none'
        )
    );
