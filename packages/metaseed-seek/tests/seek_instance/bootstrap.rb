# The one account and project the live suite works in, and the settings it
# needs. Run once per instance with SEEK_ADMIN_PASSWORD set:
#   bundle exec rails runner /seek/live/bootstrap.rb
# Prints the administrator's API token, which SEEK shows only when it is made.

password = ENV.fetch('SEEK_ADMIN_PASSWORD')
# Off by default in SEEK 1.18.3: ISA-JSON compliant ISA, the single-page view
# SEEK's ISA forms answer with, and the FAIR Data Station model upload.
Seek::Config.isa_json_compliance_enabled = true
Seek::Config.project_single_page_enabled = true
Seek::Config.fair_data_station_enabled = true

disable_authorization_checks do
  user = User.new(login: 'admin', email: 'admin@example.org',
                  password: password, password_confirmation: password)
  user.save!
  user.activate
  person = Person.create!(first_name: 'Test', last_name: 'Admin', email: 'admin@example.org')
  user.person = person
  user.save!
  person.is_admin = true
  person.save!

  programme = Programme.create!(title: 'test-programme')
  institution = Institution.create!(title: 'test-institution', country: 'NL')
  project = Project.create!(title: 'test-project', programme: programme)
  person.add_to_project_and_institution(project, institution)
  person.save!
  person.is_project_administrator = [true, project]
  person.save!

  token = ApiToken.create!(user: user, title: 'metaseed live suite')
  puts "SEEK_API_KEY=#{token.token}"
end
