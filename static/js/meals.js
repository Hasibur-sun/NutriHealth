// Meal logger: choose foods, show the totals and send them to Django.

// The chosen foods, for example { 3: 2 } means food number 3, two servings.
const selectedFoods = JSON.parse(document.querySelector("#selected-foods-data").textContent);

const foodOptions = document.querySelectorAll(".food-option");
const mealType = document.querySelector("#meal-type");
const foodSearch = document.querySelector("#food-search");
const tabs = document.querySelectorAll(".catalog-tabs button");
const categories = document.querySelectorAll(".food-categories span");

// Write text into the element with this id.
function setText(id, text) {
  document.getElementById(id).textContent = text;
}

// Round to one decimal, because 0.1 + 0.2 is not exactly 0.3 in JavaScript.
function roundOne(number) {
  return Math.round(number * 10) / 10;
}

// Make one row in "Your selection" by copying the template in meals.html.
function addSelectedRow(food, servings) {
  const template = document.querySelector("#selected-food-template");
  const row = template.content.cloneNode(true);
  const word = servings === 1 ? "serving" : "servings";

  row.querySelector("img").src = food.querySelector("img").src;
  row.querySelector("h4").textContent = food.dataset.name;
  row.querySelector(".selected-servings").textContent = `${servings} ${word} (${food.dataset.serving})`;
  row.querySelector(".selected-protein").textContent = roundOne(food.dataset.protein * servings);
  row.querySelector(".selected-carbs").textContent = roundOne(food.dataset.carbs * servings);
  row.querySelector(".selected-fat").textContent = roundOne(food.dataset.fat * servings);
  row.querySelector(".selected-calories").textContent = food.dataset.calories * servings;

  // This hidden input is what Django receives, for example food_3 = 2.
  const input = row.querySelector("input");
  input.name = `food_${food.dataset.id}`;
  input.value = servings;

  // "Remove" takes away one serving.
  row.querySelector("a").addEventListener("click", (event) => {
    event.preventDefault();
    selectedFoods[food.dataset.id] = servings - 1;
    showSelection();
  });
  document.querySelector("#selected-foods").append(row);
}

// Draw the chosen foods again and update all totals.
function showSelection() {
  document.querySelector("#selected-foods").replaceChildren();
  let count = 0;
  let calories = 0;
  let protein = 0;
  let carbs = 0;
  let fat = 0;

  foodOptions.forEach((food) => {
    const servings = selectedFoods[food.dataset.id] || 0;
    if (servings > 0) {
      addSelectedRow(food, servings);
      count += 1;
      calories += food.dataset.calories * servings;
      protein += food.dataset.protein * servings;
      carbs += food.dataset.carbs * servings;
      fat += food.dataset.fat * servings;
    }
  });

  setText("selection-type", mealType.selectedOptions[0].textContent);
  setText("selection-count", `${count} ${count === 1 ? "item" : "items"}`);
  setText("selection-calories", calories.toLocaleString());
  setText("selection-protein", `${roundOne(protein)} g`);
  setText("selection-carbs", `${roundOne(carbs)} g`);
  setText("selection-fat", `${roundOne(fat)} g`);

  const saveButton = document.querySelector("#save-meal-button");
  saveButton.textContent = `${saveButton.dataset.label} · ${calories.toLocaleString()} kcal`;
  // An empty meal cannot be saved.
  saveButton.disabled = count === 0;
}

// Show the first five foods that match the search, the tab and the category.
// Five rows fit the design; the user can search to find the other foods.
function filterFoods() {
  const searchText = foodSearch.value.trim().toLowerCase();
  const tab = document.querySelector(".catalog-tabs .is-selected").dataset.tab;
  const category = document.querySelector(".food-categories .is-selected").dataset.category;

  let visibleCount = 0;

  foodOptions.forEach((food) => {
    const matchesSearch = food.dataset.name.toLowerCase().includes(searchText);
    const matchesCategory = category === "all" || food.dataset.category === category;
    const matchesTab = tab === "all"
      || (tab === "recent" && food.dataset.recent === "yes")
      || (tab === "favorites" && food.dataset.favorite === "yes");
    const isVisible = matchesSearch && matchesCategory && matchesTab && visibleCount < 5;
    if (isVisible) {
      visibleCount += 1;
    }
    food.style.display = isVisible ? "" : "none";
  });
}

// When one button of a group is clicked, select it and filter the foods.
function connectFilterButtons(buttons) {
  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      buttons.forEach((other) => other.classList.remove("is-selected"));
      button.classList.add("is-selected");
      filterFoods();
    });
  });
}

// "+ Add" adds one serving. Clicking again adds another serving (99 at most).
foodOptions.forEach((food) => {
  food.querySelector(".food-add").addEventListener("click", () => {
    const servings = selectedFoods[food.dataset.id] || 0;
    selectedFoods[food.dataset.id] = Math.min(servings + 1, 99);
    showSelection();
  });
});

// "Save" and "Saved" change the favorite in Django, without loading the page again.
async function changeFavorite(food, link) {
  // The meal form already contains the CSRF token, so reuse it.
  const data = new FormData();
  data.append("csrfmiddlewaretoken", document.querySelector("#meal-form [name=csrfmiddlewaretoken]").value);
  const response = await fetch(link.dataset.url, { method: "POST", body: data });
  const answer = await response.json();
  food.dataset.favorite = answer.saved ? "yes" : "no";
  link.textContent = answer.saved ? "Saved" : "Save";
  setText("favorite-count", document.querySelectorAll('.food-option[data-favorite="yes"]').length);
  filterFoods();
}

foodOptions.forEach((food) => {
  const link = food.querySelector(".favorite-link");
  link.addEventListener("click", (event) => {
    event.preventDefault();
    changeFavorite(food, link);
  });
});

// "Delete" asks first, then sends the hidden delete form of that meal.
document.querySelectorAll(".delete-meal-link").forEach((link) => {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    if (confirm("Delete this meal?")) {
      document.getElementById(link.dataset.form).submit();
    }
  });
});

connectFilterButtons(tabs);
connectFilterButtons(categories);
foodSearch.addEventListener("input", filterFoods);
mealType.addEventListener("change", showSelection);
filterFoods();
showSelection();
