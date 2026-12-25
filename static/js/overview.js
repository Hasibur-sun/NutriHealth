// Overview page: the calorie card, the calorie chart and the report download.

const calorieCard = document.getElementById("calorie-stat");
const calorieTarget = Number(calorieCard.dataset.calorieTarget);
const caloriesEaten = Number(calorieCard.dataset.calorieConsumed);
// A limit from the dietitian has a different name than the calculated target.
const hasLimit = calorieCard.dataset.hasLimit === "yes";

// Writes 1234 as "1,234".
const numberFormat = new Intl.NumberFormat();
// Writes 1234 as "1.2K", because the chart has little room.
const shortFormat = new Intl.NumberFormat(undefined, {
  notation: "compact",
  maximumFractionDigits: 1
});

// The real calories of the last 30 days, oldest day first. The overview view sends them.
const last30Days = JSON.parse(document.getElementById("daily-calories-data").textContent);
last30Days.forEach((day) => {
  day.isoDate = day.date;
  // Noon is a safe time: the date cannot change because of the time zone.
  day.date = new Date(`${day.isoDate}T12:00:00`);
});
const last7Days = last30Days.slice(-7);

// The chart shows "week" first. The buttons change it to "month" and back.
let chosenPeriod = "week";

// Write text into the element with this id.
function setText(id, text) {
  document.getElementById(id).textContent = text;
}

// Write a date like "Dec 25".
function shortDate(date) {
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}


// ---------- The calorie card ----------

// Show today's calories, the progress bar and the warning.
function showCalorieCard() {
  const progress = document.getElementById("calorie-progress");
  const warning = document.getElementById("calorie-warning");
  const percent = calorieTarget > 0 ? (caloriesEaten / calorieTarget) * 100 : 0;
  // The bar cannot be wider than 100%.
  progress.setAttribute("aria-valuenow", Math.min(Math.round(percent), 100));
  document.getElementById("calorie-progress-fill").style.width = `${Math.min(percent, 100)}%`;
  setText("calorie-consumed-value", numberFormat.format(caloriesEaten));

  const target = numberFormat.format(calorieTarget);
  if (caloriesEaten > calorieTarget) {
    const over = numberFormat.format(caloriesEaten - calorieTarget);
    const targetName = hasLimit ? "dietitian limit" : "daily target";
    setText("calorie-meta", `${over} kcal over ${targetName}`);
    setText("calorie-warning-message", `You are ${over} kcal above your ${target} kcal ${targetName}.`);
    progress.classList.add("is-over-target");
    warning.hidden = false;
  } else {
    setText("calorie-meta", `of ${target} kcal ${hasLimit ? "dietitian limit" : "target"}`);
    progress.classList.remove("is-over-target");
    warning.hidden = true;
  }
}


// ---------- The calorie chart ----------

// Keep only the days with a logged meal.
function getLoggedDays(days) {
  return days.filter((day) => day.calories > 0);
}

// Return the average calories. Days without a logged meal are not counted.
// Example: 1800, 0 and 2000 kcal give (1800 + 2000) / 2 = 1900.
function getAverage(days) {
  const loggedDays = getLoggedDays(days);
  if (loggedDays.length === 0) {
    return 0;
  }
  let total = 0;
  loggedDays.forEach((day) => {
    total += day.calories;
  });
  return Math.round(total / loggedDays.length);
}

// Return the average target, because each day can have another target.
function getAverageTarget(days) {
  let total = 0;
  days.forEach((day) => {
    total += day.target;
  });
  return Math.round(total / days.length);
}

// Make one bar for each of the last 7 days.
function getWeekBars() {
  return last7Days.map((day, index) => {
    const weekday = day.date.toLocaleDateString(undefined, { weekday: "short" });
    return {
      label: index === 6 ? "Today" : weekday,
      title: `${shortDate(day.date)}: ${numberFormat.format(day.calories)} kcal`,
      calories: day.calories,
      target: day.target
    };
  });
}

// Make one bar for every 7 days of the month. 30 days give 5 bars,
// and the last bar has only 2 days.
function getMonthBars() {
  const bars = [];
  for (let start = 0; start < last30Days.length; start += 7) {
    const days = last30Days.slice(start, start + 7);
    const dates = `${shortDate(days[0].date)}–${shortDate(days[days.length - 1].date)}`;
    const calories = getAverage(days);
    bars.push({
      label: `Week ${bars.length + 1}`,
      title: `${dates}: ${numberFormat.format(calories)} kcal average across ${days.length} days`,
      calories: calories,
      target: getAverageTarget(days)
    });
  }
  return bars;
}

// Return the HTML of one bar. The highest number of the chart fills 100% of the height.
// Example: with 2000 as the highest number, a day with 1500 kcal is 75% high.
function getBarHtml(bar, highest) {
  // Even an empty day gets 4%, so a small bar is visible.
  const height = Math.max((bar.calories / highest) * 100, 4);
  const barClass = bar.calories > bar.target ? "is-over-target" : "";
  return `<div class="chart-day" aria-hidden="true" title="${bar.title}">
    <strong class="chart-value">${shortFormat.format(bar.calories)}</strong>
    <div class="chart-track"><span class="${barClass}" style="height: ${height}%"></span></div>
    <span class="chart-label">${bar.label}</span>
  </div>`;
}

// Draw all bars next to each other.
function drawBars(bars) {
  const chart = document.getElementById("calorie-chart");
  let highest = 0;
  bars.forEach((bar) => {
    highest = Math.max(highest, bar.calories, bar.target);
  });
  chart.style.gridTemplateColumns = `repeat(${bars.length}, minmax(0, 1fr))`;
  chart.innerHTML = bars.map((bar) => getBarHtml(bar, highest)).join("");
}

// Describe the chart in words for people who use a screen reader.
function describeChart(bars, days, periodName) {
  const values = bars.map((bar) => `${bar.label}: ${numberFormat.format(bar.calories)} calories`).join("; ");
  const average = numberFormat.format(getAverage(days));
  const target = numberFormat.format(getAverageTarget(days));
  document.getElementById("calorie-chart").setAttribute(
    "aria-label",
    `${periodName} calorie intake trend. ${values}. Average ${average} calories per day against a ${target} calorie target.`
  );
}

// Show the average and the texts around the chart.
function showChartTexts(days, isMonth) {
  const loggedDays = getLoggedDays(days);
  const goodDays = loggedDays.filter((day) => day.calories <= day.target);
  document.getElementById("calorie-average").innerHTML =
    `${numberFormat.format(getAverage(days))} <small>kcal/day</small>`;
  setText("calorie-trend-insight", `${goodDays.length} of ${loggedDays.length} logged days at or below your daily target`);
  setText("trend-eyebrow", isMonth ? "LAST 30 DAYS" : "LAST 7 DAYS");
  setText("calorie-average-label", isMonth ? "monthly average" : "weekly average");
  setText("chart-caption-label", isMonth ? "Average daily intake by week" : "Daily calorie intake");
  setText("chart-period-summary", isMonth ? "Last 30 days · daily average" : "Last 7 days");
}

// Show the chart of one period: "week" or "month".
function showTrend(period) {
  chosenPeriod = period;
  const isMonth = period === "month";
  const days = isMonth ? last30Days : last7Days;
  const bars = isMonth ? getMonthBars() : getWeekBars();
  drawBars(bars);
  describeChart(bars, days, isMonth ? "Monthly" : "Weekly");
  showChartTexts(days, isMonth);

  // Mark the chosen button.
  document.querySelectorAll(".trend-period-button").forEach((button) => {
    const isChosen = button.dataset.period === period;
    button.classList.toggle("is-active", isChosen);
    button.setAttribute("aria-pressed", isChosen);
  });
}


// ---------- The report ----------

// Return the five cells of one day in the report.
function getReportRow(day) {
  if (day.calories === 0) {
    return [day.isoDate, 0, day.target, "", "No meals logged"];
  }
  const difference = day.calories - day.target;
  const status = difference > 0 ? "Over target" : "Within target";
  return [day.isoDate, day.calories, day.target, difference, status];
}

// Return the report as CSV text: one line for each day, with quotes around each cell.
function getReportText(days) {
  const rows = [["Date", "Calories consumed (kcal)", "Daily target (kcal)", "Difference (kcal)", "Status"]];
  days.forEach((day) => rows.push(getReportRow(day)));
  return rows.map((row) => row.map((cell) => `"${cell}"`).join(",")).join("\r\n");
}

// Make a CSV file of the chosen period and download it.
function downloadReport() {
  const isMonth = chosenPeriod === "month";
  const text = getReportText(isMonth ? last30Days : last7Days);
  // "\uFEFF" at the start tells Excel that the file is UTF-8 text.
  const file = new Blob(["\uFEFF", text], { type: "text/csv;charset=utf-8" });
  const address = URL.createObjectURL(file);
  const today = last7Days[6].isoDate;

  // A browser downloads a file when a link is clicked, so make a hidden link and click it.
  const link = document.createElement("a");
  link.href = address;
  link.download = `nutrihealth-calorie-report-${chosenPeriod}-${today}.csv`;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  // Free the memory of the file after the download has started.
  setTimeout(() => URL.revokeObjectURL(address), 1000);
  setText("report-status", `${isMonth ? "Monthly" : "Weekly"} calorie report downloaded as a CSV file.`);
}


// ---------- Start ----------

showCalorieCard();
showTrend("week");
document.querySelectorAll(".trend-period-button").forEach((button) => {
  button.addEventListener("click", () => showTrend(button.dataset.period));
});
document.getElementById("download-calorie-report").addEventListener("click", downloadReport);
