BWUI.bind(document.getElementById("language-button"));
// Form Validation
        const registerForm = document.getElementById("register-form");
        const formMessage = document.getElementById("form-message");

        registerForm.addEventListener("submit", async function(event) {

            event.preventDefault();

            const ownerName = document.getElementById("owner-name");
            const businessName = document.getElementById("business-name");
            const isArabic = document.documentElement.lang === "ar";

            ownerName.setCustomValidity(ownerName.value.trim()
                ? ""
                : (isArabic ? "يرجى إدخال اسم صاحب الحساب." : "Please enter the owner's full name."));
            businessName.setCustomValidity(businessName.value.trim()
                ? ""
                : (isArabic ? "يرجى إدخال اسم المؤسسة." : "Please enter your business name."));

            registerForm.classList.add("was-validated");

            if (!registerForm.checkValidity()) {

                formMessage.classList.add("d-none");
                return;

            }

            const button = registerForm.querySelector('[type="submit"]');
            button.disabled = true;
            formMessage.classList.remove("d-none", "status-error", "status-success");
            formMessage.textContent = BWUI.label("Connecting…");
            try {
                await BranchWiseAPI.auth.register({owner_name: ownerName.value.trim(), business_name: businessName.value.trim(), email: document.getElementById('email').value.trim(), password: document.getElementById('password').value});
                formMessage.classList.add("status-success");
                formMessage.textContent = isArabic ? "تم إنشاء الحساب. سجل الدخول الآن." : "Account created. Please sign in.";
                location.assign('/index.html');
            } catch(error) {
                formMessage.classList.add("status-error");
                formMessage.textContent = error.message;
            } finally { button.disabled = false; }

        });

        ["owner-name", "business-name"].forEach(function(id) {
            document.getElementById(id).addEventListener("input", function() {
                const isArabic = document.documentElement.lang === "ar";
                const message = id === "owner-name"
                    ? (isArabic ? "يرجى إدخال اسم صاحب الحساب." : "Please enter the owner's full name.")
                    : (isArabic ? "يرجى إدخال اسم المؤسسة." : "Please enter your business name.");
                this.setCustomValidity(this.value.trim() ? "" : message);
            });
        });