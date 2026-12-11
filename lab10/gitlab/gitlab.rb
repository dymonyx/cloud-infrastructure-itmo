require 'fileutils'

trusted_certs = '/etc/gitlab/trusted-certs'
FileUtils.mkdir_p(trusted_certs, mode: 0o755)
FileUtils.install('/lab10.crt', File.join(trusted_certs, 'lab10.crt'), mode: 0o644)

external_url 'https://gitlab.lab10'
nginx['listen_port'] = 80
nginx['listen_https'] = false
letsencrypt['enable'] = false

registry_external_url 'https://registry.lab10'
registry_nginx['listen_port'] = 5050
registry_nginx['listen_https'] = false

puma['worker_processes'] = 2
sidekiq['concurrency'] = 10
prometheus_monitoring['enable'] = false

gitlab_rails['omniauth_enabled'] = true
gitlab_rails['omniauth_allow_single_sign_on'] = ['openid_connect']
gitlab_rails['omniauth_block_auto_created_users'] = false
gitlab_rails['omniauth_providers'] = [
  {
    name: 'openid_connect',
    label: 'Keycloak',
    args: {
      name: 'openid_connect',
      scope: %w[openid profile email],
      response_type: 'code',
      issuer: 'https://keycloak.lab10/realms/chainwise',
      discovery: true,
      client_auth_method: 'basic',
      uid_field: 'sub',
      pkce: true,
      client_options: {
        identifier: 'gitlab',
        secret: ENV.fetch('GITLAB_OIDC_SECRET'),
        redirect_uri: 'https://gitlab.lab10/users/auth/openid_connect/callback'
      }
    }
  }
]
