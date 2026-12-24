export async function api(endpoint, options = {}) {
  const response = await fetch('/api/' + endpoint, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(typeof result.detail === 'string' ? result.detail : 'Проверьте введённые данные.');
  }
  return result;
}

export function post(endpoint, data) {
  return api(endpoint, { method: 'POST', body: JSON.stringify(data) });
}
