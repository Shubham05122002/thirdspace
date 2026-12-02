import { test, expect } from '@playwright/test';

test('a signed-out visitor is redirected away from a protected route', async ({ page }) => {
  await page.goto('/feed');
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: 'ThirdSpace' })).toBeVisible();
  await expect(page.getByLabel('Email')).toBeVisible();
  await expect(page.getByLabel('Password')).toBeVisible();
});

test('login screen supports switching to signup and password-reset modes', async ({ page }) => {
  await page.goto('/');

  await page.getByRole('button', { name: 'Create an account' }).click();
  await expect(page.getByRole('button', { name: 'Create account' })).toBeVisible();

  await page.getByRole('button', { name: 'Log in' }).last().click();
  await expect(page.getByRole('button', { name: 'Log in' }).first()).toBeVisible();

  await page.getByRole('button', { name: 'Forgot password?' }).click();
  await expect(page.getByRole('button', { name: 'Send reset link' })).toBeVisible();
  await expect(page.getByLabel('Password')).toHaveCount(0);
});
