document.addEventListener("DOMContentLoaded", function () {
    const toggleButtons = document.querySelectorAll(".toggle-eye");
    toggleButtons.forEach(btn => {
        btn.addEventListener("click", function () {
            const input = this.closest(".password-wrapper").querySelector(".input-ctrl");
            if (input.type === "password") {
                input.type = "text";
                this.textContent = "🙈";
            } else {
                input.type = "password";
                this.textContent = "👁️";
            }
        });
    });

    const signupForm = document.getElementById("signupForm");
    if (signupForm) {
        signupForm.addEventListener("submit", function (e) {
            const password = document.getElementById("password").value;
            const pwdErr = document.getElementById("password_err");
            const hasAlpha = /[a-zA-Z]/.test(password);
            const hasNum = /[0-9]/.test(password);

            if (password.length < 6 || !hasAlpha || !hasNum) {
                pwdErr.textContent = "Password must be alphanumeric and contain at least 6 characters.";
                pwdErr.style.display = "block";
                e.preventDefault();
            } else {
                pwdErr.style.display = "none";
            }
        });
    }

    const entryForm = document.getElementById("manualEntryForm");
    if (entryForm) {
        entryForm.addEventListener("submit", function (e) {
            const city = document.getElementById("city_name").value;
            const cityErr = document.getElementById("city_err");
            if (/[0-9]/.test(city)) {
                cityErr.textContent = "City names cannot contain numbers.";
                cityErr.style.display = "block";
                e.preventDefault();
            } else {
                cityErr.style.display = "none";
            }
        });
    }

    const predictForm = document.getElementById("predictionForm");
    if (predictForm) {
        predictForm.addEventListener("submit", function (e) {
            const city = document.getElementById("predict_city").value;
            const cityErr = document.getElementById("predict_city_err");
            if (/[0-9]/.test(city)) {
                cityErr.textContent = "City names cannot contain numbers.";
                cityErr.style.display = "block";
                e.preventDefault();
            } else {
                cityErr.style.display = "none";
            }
        });
    }
});
