import { useState } from 'react';

import { addDays } from '../api/client';
import type { FilterOptions } from '../api/types';
import { formatDate } from '../format';
import type { DashboardActions, DashboardState } from '../hooks/useDashboardState';

interface Props {
  options?: FilterOptions;
  state: DashboardState;
  actions: DashboardActions;
  activeFilterCount: number;
}

interface Preset {
  label: string;
  start: string | null;
  end: string | null;
}

/**
 * Presets are anchored to the dataset's most recent order, not to today. The data ends in the
 * past, so a "last 30 days" measured from the wall clock would show an empty dashboard.
 */
function buildPresets(lastDay: string): Preset[] {
  return [
    { label: 'Last 30 days', start: addDays(lastDay, -29), end: lastDay },
    { label: 'Last 90 days', start: addDays(lastDay, -89), end: lastDay },
    { label: 'Last 12 months', start: addDays(lastDay, -364), end: lastDay },
    { label: 'All time', start: null, end: null },
  ];
}

export function FilterBar({ options, state, actions, activeFilterCount }: Props) {
  const [showMore, setShowMore] = useState(
    state.categories.length > 0 || state.cities.length > 0,
  );

  const bounds = options?.date_range;
  const presets = bounds?.max ? buildPresets(bounds.max) : [];
  const isActivePreset = (preset: Preset) =>
    state.start === preset.start && state.end === preset.end;

  return (
    <div className="filter-bar">
      <div className="filter-row">
        <span className="filter-label">Date range</span>
        <div className="chip-group">
          {presets.map((preset) => (
            <button
              key={preset.label}
              type="button"
              className={`chip ${isActivePreset(preset) ? 'chip-on' : ''}`}
              onClick={() => actions.setRange(preset.start, preset.end)}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <div className="date-inputs">
          <label>
            From
            <input
              type="date"
              value={state.start ?? ''}
              min={bounds?.min ?? undefined}
              max={state.end ?? bounds?.max ?? undefined}
              onChange={(event) => actions.setRange(event.target.value || null, state.end)}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={state.end ?? ''}
              min={state.start ?? bounds?.min ?? undefined}
              max={bounds?.max ?? undefined}
              onChange={(event) => actions.setRange(state.start, event.target.value || null)}
            />
          </label>
        </div>
      </div>

      <div className="filter-row">
        <span className="filter-label">Brand</span>
        <div className="chip-group">
          {(options?.brands ?? []).map((brand) => (
            <button
              key={brand.id}
              type="button"
              className={`chip ${state.brandIds.includes(brand.id) ? 'chip-on' : ''}`}
              onClick={() => actions.toggleBrand(brand.id)}
            >
              {brand.name}
            </button>
          ))}
        </div>
        <div className="filter-row-end">
          <button type="button" className="link-button" onClick={() => setShowMore(!showMore)}>
            {showMore ? 'Fewer filters' : 'More filters'}
          </button>
          {activeFilterCount > 0 ? (
            <button type="button" className="link-button" onClick={actions.clearFilters}>
              Clear all ({activeFilterCount})
            </button>
          ) : null}
        </div>
      </div>

      {showMore ? (
        <>
          <div className="filter-row">
            <span className="filter-label">Category</span>
            <div className="chip-group">
              {(options?.categories ?? []).map((category) => (
                <button
                  key={category}
                  type="button"
                  className={`chip ${state.categories.includes(category) ? 'chip-on' : ''}`}
                  onClick={() => actions.toggleCategory(category)}
                >
                  {category}
                </button>
              ))}
            </div>
          </div>
          <div className="filter-row">
            <span className="filter-label">City</span>
            <div className="chip-group">
              {(options?.cities ?? []).map((city) => (
                <button
                  key={city}
                  type="button"
                  className={`chip ${state.cities.includes(city) ? 'chip-on' : ''}`}
                  onClick={() => actions.toggleCity(city)}
                >
                  {city}
                </button>
              ))}
            </div>
          </div>
        </>
      ) : null}

      <p className="filter-summary">
        {state.start || state.end ? (
          <>
            Showing{' '}
            <strong>
              {state.start ? formatDate(state.start) : 'the start of the data'} to{' '}
              {state.end ? formatDate(state.end) : 'the end of the data'}
            </strong>{' '}
            (both days included).
          </>
        ) : (
          <>
            Showing all data
            {bounds?.min && bounds?.max
              ? `, ${formatDate(bounds.min)} to ${formatDate(bounds.max)}`
              : ''}
            .
          </>
        )}
      </p>
    </div>
  );
}
