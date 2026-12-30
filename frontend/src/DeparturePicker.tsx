import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { createPortal } from "react-dom";
import { CalendarDotsIcon } from "@phosphor-icons/react/CalendarDots";
import { CaretDownIcon } from "@phosphor-icons/react/CaretDown";
import { CaretLeftIcon } from "@phosphor-icons/react/CaretLeft";
import { CaretRightIcon } from "@phosphor-icons/react/CaretRight";
import { XIcon } from "@phosphor-icons/react/X";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { localInput, possibleDepartures } from "./clock";

type Props = {
  zone?: string | null;
  local: string;
  choice: string;
  error?: string;
  onConfirm: (local: string, choice: string) => void;
};

// Calendar cells represent civil dates. UTC arithmetic keeps the browser's
// timezone and daylight-saving transitions out of day and month navigation.
const dayMs = 86_400_000;
const dateKey = (day: number) => new Date(day).toISOString().slice(0, 10);
const formatDay = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});
const formatMonth = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  month: "long",
  year: "numeric",
});
const shortDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  day: "numeric",
  month: "short",
  year: "numeric",
});
const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function Calendar({
  day,
  today,
  select,
}: {
  day: number;
  today: number;
  select: (day: number) => void;
}) {
  const grid = useRef<HTMLDivElement>(null);
  const current = new Date(day);
  const year = current.getUTCFullYear();
  const month = current.getUTCMonth();
  const first = Date.UTC(year, month, 1);
  const next = Date.UTC(year, month + 1, 1);
  const keyboardMove = useRef(false);
  useLayoutEffect(() => {
    if (!keyboardMove.current) return;
    keyboardMove.current = false;
    grid.current
      ?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')
      ?.focus();
  }, [day]);

  function changeMonth(direction: number) {
    const start = Date.UTC(year, month + direction, 1);
    const last = Date.UTC(year, month + direction + 1, 0);
    const date = Math.max(
      today,
      Math.min(last, start + (current.getUTCDate() - 1) * dayMs),
    );
    select(date);
  }

  function navigate(event: KeyboardEvent<HTMLButtonElement>, date: number) {
    const weekday = new Date(date).getUTCDay();
    const steps: Record<string, number> = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowUp: -7,
      ArrowDown: 7,
      Home: -weekday,
      End: 6 - weekday,
    };
    const step = steps[event.key];
    if (step === undefined) return;
    event.preventDefault();
    const target = Math.max(today, date + step * dayMs);
    if (target === date) return;
    keyboardMove.current = true;
    select(target);
  }

  return (
    <div className="departure-calendar">
      <div className="month-nav">
        <Button
          type="button"
          variant="ghost"
          aria-label="Previous month"
          disabled={first <= today}
          onClick={() => changeMonth(-1)}
        >
          <CaretLeftIcon size={18} aria-hidden />
        </Button>
        <h3 aria-live="polite">{formatMonth.format(first)}</h3>
        <Button
          type="button"
          variant="ghost"
          aria-label="Next month"
          onClick={() => changeMonth(1)}
        >
          <CaretRightIcon size={18} aria-hidden />
        </Button>
      </div>
      <div
        className="departure-grid"
        ref={grid}
        role="group"
        aria-label="Departure date"
      >
        {weekdays.map((name) => (
          <span key={name} aria-hidden>
            {name}
          </span>
        ))}
        {Array.from({ length: (next - first) / dayMs }, (_, i) => {
          const date = first + i * dayMs;
          return (
            <button
              key={date}
              type="button"
              style={
                i === 0
                  ? { gridColumnStart: new Date(first).getUTCDay() + 1 }
                  : undefined
              }
              aria-label={formatDay.format(date)}
              aria-pressed={date === day}
              aria-current={date === today ? "date" : undefined}
              tabIndex={date === day ? 0 : -1}
              disabled={date < today}
              onKeyDown={(event) => navigate(event, date)}
              onClick={() => select(date)}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function DepartureDialog({
  zone,
  local,
  choice,
  onConfirm,
  onDismiss,
}: Props & { onDismiss: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [now] = useState(() => Date.now());
  const calendarZone = zone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
  const today = Date.parse(
    localInput(new Date(now).toISOString(), calendarZone).slice(0, 10),
  );
  const initial =
    local || localInput(new Date(now + 3_600_000).toISOString(), calendarZone);
  const [day, setDay] = useState(() =>
    Math.max(today, Date.parse(initial.slice(0, 10))),
  );
  const [hour, setHour] = useState(initial.slice(11, 13));
  const [minute, setMinute] = useState(initial.slice(14, 16));
  const [offset, setOffset] = useState(choice);
  const validClock =
    /^\d{1,2}$/.test(hour) &&
    /^\d{1,2}$/.test(minute) &&
    Number(hour) < 24 &&
    Number(minute) < 60;
  const value =
    dateKey(day) + "T" + hour.padStart(2, "0") + ":" + minute.padStart(2, "0");
  const options = validClock ? possibleDepartures(value, zone) : [];
  const departure =
    options.length === 1
      ? options[0]?.value
      : options.find((o) => o.value === offset)?.value;
  const error = !validClock
    ? "Enter an hour from 00 to 23 and minutes from 00 to 59."
    : zone && !options.length
      ? "Clocks skip this time. Choose another time."
      : departure && Date.parse(departure) < Date.now()
        ? "Choose a future departure."
        : undefined;

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    element.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus();
  }, []);

  function confirm() {
    if (error || (zone && !departure)) return;
    onConfirm(value, departure ?? "");
    dialog.current?.close();
  }

  return createPortal(
    <dialog
      ref={dialog}
      className="departure-dialog"
      aria-labelledby="departure-heading"
      onChange={(event) => event.stopPropagation()}
      onClose={onDismiss}
    >
      <div className="departure-header">
        <div>
          <h2 id="departure-heading">Departure</h2>
          <p>
            {zone ?? "Origin time · Select an origin to confirm the timezone"}
          </p>
        </div>
        <Button
          type="button"
          variant="ghost"
          aria-label="Close departure picker"
          onClick={() => dialog.current?.close()}
        >
          <XIcon size={20} aria-hidden />
        </Button>
      </div>
      <div className="departure-body">
        <Calendar
          day={day}
          today={today}
          select={(date) => {
            setDay(date);
            setOffset("");
          }}
        />
        <div className="departure-time">
          <h3>
            Time <small>24-hour</small>
          </h3>
          <div className="time-inputs">
            <Input
              type="number"
              name="departure_hour"
              aria-label="Hour"
              inputMode="numeric"
              autoComplete="off"
              min={0}
              max={23}
              value={hour}
              onFocus={(e) => e.currentTarget.select()}
              onChange={(e) => {
                setHour(e.target.value);
                setOffset("");
              }}
            />
            <span aria-hidden>:</span>
            <Input
              type="number"
              name="departure_minute"
              aria-label="Minute"
              inputMode="numeric"
              autoComplete="off"
              min={0}
              max={59}
              value={minute}
              onFocus={(e) => e.currentTarget.select()}
              onChange={(e) => {
                setMinute(e.target.value);
                setOffset("");
              }}
            />
          </div>
          <p className="departure-date" aria-live="polite">
            {formatDay.format(day)}
          </p>
          {options.length > 1 && (
            <fieldset className="offset-choice">
              <legend>Clocks change. Choose a UTC offset.</legend>
              {options.map((option) => (
                <label key={option.value}>
                  <input
                    type="radio"
                    name="offset"
                    checked={offset === option.value}
                    onChange={() => setOffset(option.value)}
                  />
                  {option.label}
                </label>
              ))}
            </fieldset>
          )}
          {error && <p role="alert">{error}</p>}
        </div>
      </div>
      <div className="departure-actions">
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setDay(today);
            setOffset("");
          }}
        >
          Today
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={() => dialog.current?.close()}
        >
          Cancel
        </Button>
        <Button
          type="button"
          disabled={!!error || (!!zone && !departure)}
          onClick={confirm}
        >
          Set departure
        </Button>
      </div>
    </dialog>,
    document.body,
  );
}

export function DeparturePicker(props: Props) {
  const [open, setOpen] = useState(false);
  const { local, zone, error } = props;
  return (
    <div className="departure-field">
      <label htmlFor="departure">
        Departure <small>{zone ?? "Origin time"}</small>
      </label>
      <Button
        id="departure"
        type="button"
        variant="outline"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-invalid={!!error}
        aria-describedby={error ? "time-error" : undefined}
        onClick={() => setOpen(true)}
      >
        <CalendarDotsIcon size={18} aria-hidden />
        {local
          ? shortDate.format(Date.parse(local.slice(0, 10))) +
            " · " +
            local.slice(11)
          : "Choose date and time"}
        <CaretDownIcon size={16} aria-hidden />
      </Button>
      {open && <DepartureDialog {...props} onDismiss={() => setOpen(false)} />}
    </div>
  );
}
