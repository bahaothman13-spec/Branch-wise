'use strict';
// Account and settings: authenticated API only. Never insert credentials into the page.
(() => {
  const api = window.BranchWiseAPI;
  const $ = id => document.getElementById(id);
  let currentProfile = null;
  let currentBusiness = null;
  const unwrap = response => response?.data ?? response;

  function notify(message, error = false) {
    const box = $('settings-message');
    BWUI.localized(box,message);
    box.dataset.error = String(error);
    box.hidden = false;
  }
  function busy(form, state) {
    for (const button of form.querySelectorAll('button')) button.disabled = state;
  }
  function renderProfile(profile, prefill = true) {
    currentProfile = profile;
    $('profile-name').textContent = profile.name || '—';
    $('profile-email').textContent = profile.email || '—';
    BWUI.localized($('profile-role'), profile.role || '—');
    BWUI.localized($('profile-status'), profile.is_active === true ? 'Active' : profile.is_active === false ? 'Inactive' : '—');
    $('profile-avatar').textContent = (profile.name || 'BW').trim().slice(0,2).toUpperCase();
    if (prefill) {
      $('profile-name-input').value = profile.name || '';
      $('profile-email-input').value = profile.email || '';
    }
  }
  async function load() {
    const profile = unwrap(await api.auth.me());
    renderProfile(profile);
    $('business-card').hidden = profile.role !== 'Owner';
    if (profile.role === 'Owner') {
      const business = unwrap(await api.get('/business/settings'));
      currentBusiness = business;
      $('business-name-input').value = business.business_name || '';
      $('business-email-input').value = business.email || '';
    } else currentBusiness = null;
  }
  async function submit(form, request, success) {
    busy(form, true);
    try { await request(); notify(success); }
    catch (error) { notify(error.message || 'Unable to save changes.', true); }
    finally { busy(form, false); }
  }
  $('profile-form').addEventListener('submit', event => {
    event.preventDefault();
    const form = event.currentTarget;
    const name = $('profile-name-input').value.trim();
    const email = $('profile-email-input').value.trim();
    if (!name || !email) return notify('Please provide a name and email.', true);
    const changes = {};
    if (name !== currentProfile?.name) changes.name = name;
    if (email !== currentProfile?.email) changes.email = email;
    if (!Object.keys(changes).length) return notify('No profile changes to save.');
    submit(form, async () => {
      const result = await api.patch('/users/me', changes);
      renderProfile(unwrap(result));
    }, 'Profile updated successfully.');
  });
  $('business-form').addEventListener('submit', event => {
    event.preventDefault();
    if (currentProfile?.role !== 'Owner') return notify('Permission denied.', true);
    const form = event.currentTarget;
    const name = $('business-name-input').value.trim();
    const email = $('business-email-input').value.trim();
    if (!name || !email) return notify('Please complete the business name and email.', true);
    const changes = {};
    if (name !== currentBusiness?.business_name) changes.business_name = name;
    if (email !== currentBusiness?.email) changes.email = email;
    if (!Object.keys(changes).length) return notify('No business changes to save.');
    submit(form, async () => {
      const result = await api.patch('/business/settings', changes);
      currentBusiness = unwrap(result);
      $('business-name-input').value = currentBusiness.business_name || '';
      $('business-email-input').value = currentBusiness.email || '';
    }, 'Business settings saved successfully.');
  });
  $('password-form').addEventListener('submit', event => {
    event.preventDefault();
    const form = event.currentTarget;
    const current_password = $('current-password').value;
    const new_password = $('new-password').value;
    const confirm_password = $('confirm-password').value;
    if (new_password !== confirm_password) return notify('New passwords do not match.', true);
    submit(form, async () => {
      await api.patch('/users/me/password', {current_password, new_password, confirm_password});
      form.reset();
    }, 'Password updated successfully.');
  });
  $('refresh-settings').addEventListener('click', async event => {
    const button = event.currentTarget; button.disabled = true;
    try { await load(); notify('Account data refreshed.'); }
    catch (error) { notify(error.message || 'Unable to refresh.', true); }
    finally { button.disabled = false; }
  });
  (async () => {
    try {
      await load();
      window.BWUI?.nav(currentProfile, api, error => notify(error.message || 'Navigation error.', true));
    } catch (error) {
      if (error.status === 401) location.replace('/index.html');
      else notify(error.message || 'Unable to load account settings.', true);
    }
  })();
})();
