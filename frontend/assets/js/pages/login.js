let currentLanguage = BWUI.get();
BWUI.onChange(value=>{currentLanguage=value;});
// Login Form Validation
        document.getElementById("login-form").addEventListener(
            "submit", async function(event) {

                event.preventDefault();

                const form = this;
                const emailInput = document.getElementById("email");
                emailInput.value = emailInput.value.trim();
                const password = document.getElementById("password").value;
                const message = document.getElementById("form-message");

                form.classList.add("was-validated");

                if (!form.checkValidity()) {
                    message.style.display = "none";
                    return;
                }

                const button = form.querySelector('[type="submit"]');
                button.disabled = true;
                message.style.display = "block";
                message.className = "alert alert-info";
                message.textContent = BWUI.label("Connecting…");
                try {
                    const result = await BranchWiseAPI.auth.login({email: emailInput.value, password});
                    location.assign(result.data.onboarding?.required ? '/pages/branches.html' : '/pages/dashboard.html');
                } catch (error) {
                    message.className = "alert alert-danger";
                    message.textContent = error.message;
                } finally { button.disabled = false; }

            }
        );
BWUI.bind(document.getElementById("language-button"));
