using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using UISampleSpark.Core.Models;
using UISampleSpark.UI.Themes;

namespace UISampleSpark.UI.Tests;

[TestClass]
[DoNotParallelize]
public sealed class ReactDemoTests
{
    private sealed class TestFactory : WebApplicationFactory<Program>
    {
        protected override void ConfigureWebHost(IWebHostBuilder builder) =>
            builder.ConfigureAppConfiguration((_, configuration) =>
                configuration.AddInMemoryCollection(new Dictionary<string, string?>
                {
                    ["ApiSecurity:RequireApiKey"] = "false"
                }));
    }

    private static TestFactory CreateFactory() => new();

    [TestMethod]
    [DataRow("/react/bootstrap/", "make-bold")]
    [DataRow("/react/tailwind/", "make-bold-tailwind")]
    [DataRow("/react/bootstrap", "make-bold")]
    [DataRow("/react/tailwind", "make-bold-tailwind")]
    [DataRow("/react/bootstrap/directory", "make-bold")]
    [DataRow("/react/tailwind/directory", "make-bold-tailwind")]
    public async Task OldReactAddresses_LeadToTheAppWithAThemeFromThatFramework(string path, string theme)
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using HttpResponseMessage response = await client.GetAsync(path).ConfigureAwait(false);
        string html = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.OK, response.StatusCode);
        Assert.AreEqual($"/react/?theme={theme}", response.RequestMessage!.RequestUri!.PathAndQuery);
        StringAssert.Contains(html, "<title>React + Themes");
        StringAssert.Contains(html, $"data-theme=\"{theme}\"");
        StringAssert.Contains(html, "type=\"module\"");
        Assert.IsFalse(html.Contains("text/babel", StringComparison.Ordinal));
    }

    [TestMethod]
    [DataRow("/react/bootstrap/missing.js")]
    [DataRow("/react/tailwind/missing.css")]
    [DataRow("/react/missing.js")]
    [DataRow("/react/themes/missing.css")]
    [DataRow("/api/integrations/proxy?url=https://example.com")]
    public async Task MissingAssetsAndUnknownIntegrations_DoNotReturnSpaHtml(string path)
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using HttpResponseMessage response = await client.GetAsync(path).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, response.StatusCode);
    }

    [TestMethod]
    [DataRow("/react", null, "make-bold")]
    [DataRow("/react/", null, "make-bold")]
    [DataRow("/react/?theme=sketchy", null, "sketchy")]
    [DataRow("/react/", "make-bold-tailwind", "make-bold-tailwind")]
    [DataRow("/react/?theme=sketchy", "make-bold-tailwind", "sketchy")]
    [DataRow("/react/?theme=../../appsettings", null, "make-bold")]
    [DataRow("/react/?theme=%22%3E%3Cscript%3E", "sketchy", "sketchy")]
    [DataRow("/react/", "unknown", "make-bold")]
    public async Task SharedReactApp_LinksOnlyKnownThemes(string path, string? cookie, string expected)
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using var request = new HttpRequestMessage(HttpMethod.Get, path);
        if (cookie is not null)
        {
            request.Headers.Add("Cookie", $"spk-theme={cookie}");
        }

        using HttpResponseMessage response = await client.SendAsync(request).ConfigureAwait(false);
        string html = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.OK, response.StatusCode);
        StringAssert.Contains(html, $"data-theme=\"{expected}\" href=\"/");
        Assert.IsFalse(html.Contains("<!--spk-theme-->", StringComparison.Ordinal));
        Assert.IsFalse(html.Contains("appsettings", StringComparison.Ordinal));

    }

    [TestMethod]
    public async Task EveryTheme_DefinesTheWholeContract()
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using JsonDocument? contract = await client.GetFromJsonAsync<JsonDocument>("/_content/WebSpark.Bootswatch/themes/spk-contract.json").ConfigureAwait(false);
        Assert.IsNotNull(contract);
        string[] tokens = contract.RootElement.GetProperty("tokens").EnumerateArray().Select(item => $"--spk-{item.GetString()}:").ToArray();
        string[] classes = contract.RootElement.GetProperty("classes").EnumerateObject()
            .SelectMany(group => group.Value.EnumerateArray()).Select(item => item.GetString()!).ToArray();
        IReadOnlyList<SpkTheme> themes = factory.Services.GetRequiredService<SpkThemeCatalog>().Themes;
        Assert.IsTrue(themes.Select(theme => theme.Framework).Distinct().Count() == 2);

        foreach (SpkTheme theme in themes)
        {
            string css = await client.GetStringAsync(theme.Href).ConfigureAwait(false);
            StringAssert.Contains(theme.Href, "?v=");
            CollectionAssert.AreEqual(Array.Empty<string>(), tokens.Where(token => !css.Contains(token, StringComparison.Ordinal)).ToArray(), theme.Id);
            CollectionAssert.AreEqual(Array.Empty<string>(), classes.Where(name => !Regex.IsMatch(css, $@"\.{name}(?![\w-])")).ToArray(), theme.Id);
        }
    }

    [TestMethod]
    public async Task OpenApi_AllowsNewDepartmentIdentifiers()
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using JsonDocument? document = await client.GetFromJsonAsync<JsonDocument>("/openapi/v1.json").ConfigureAwait(false);
        Assert.IsNotNull(document);
        JsonElement schema = document.RootElement.GetProperty("components").GetProperty("schemas").GetProperty("EmployeeDepartmentEnum");
        Assert.IsFalse(schema.TryGetProperty("enum", out _), "Department ids must not be limited to the legacy enum choices.");
    }

    [TestMethod]
    public async Task DepartmentCrud_ValidatesAndProtectsAssignedEmployees()
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        using HttpResponseMessage invalid = await client.PostAsJsonAsync("/api/department",
            new { Name = " ", Description = "" }).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, invalid.StatusCode);
        using HttpResponseMessage created = await client.PostAsJsonAsync("/api/department",
            new { Name = "React Operations", Description = "Shared department" }).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.Created, created.StatusCode);
        DepartmentDto? team = await created.Content.ReadFromJsonAsync<DepartmentDto>().ConfigureAwait(false);
        Assert.IsNotNull(team);
        using HttpResponseMessage duplicate = await client.PostAsJsonAsync("/api/department",
            new { Name = " react operations ", Description = "" }).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, duplicate.StatusCode);
        using HttpResponseMessage updated = await client.PutAsJsonAsync($"/api/department/{team.Id}",
            new { Name = "React Engineering", Description = "Updated department" }).ConfigureAwait(false);
        updated.EnsureSuccessStatusCode();
        DepartmentDto? found = await client.GetFromJsonAsync<DepartmentDto>($"/api/department/{team.Id}").ConfigureAwait(false);
        Assert.AreEqual("React Engineering", found?.Name);

        using HttpResponseMessage employeeResponse = await client.PostAsJsonAsync("/api/employee", new EmployeeDto
        {
            Name = "Assigned department test", Age = 30, State = "TX", Country = "USA",
            Department = (EmployeeDepartmentEnum)team.Id
        }).ConfigureAwait(false);
        employeeResponse.EnsureSuccessStatusCode();
        EmployeeDto? employee = await employeeResponse.Content.ReadFromJsonAsync<EmployeeDto>().ConfigureAwait(false);
        Assert.IsNotNull(employee);
        using HttpResponseMessage blocked = await client.DeleteAsync($"/api/department/{team.Id}").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, blocked.StatusCode);
        using HttpResponseMessage removedEmployee = await client.DeleteAsync($"/api/employee/{employee.Id}").ConfigureAwait(false);
        removedEmployee.EnsureSuccessStatusCode();
        using HttpResponseMessage removedTeam = await client.DeleteAsync($"/api/department/{team.Id}").ConfigureAwait(false);
        removedTeam.EnsureSuccessStatusCode();
        using HttpResponseMessage missing = await client.GetAsync($"/api/department/{team.Id}").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, missing.StatusCode);
    }

    [TestMethod]
    public async Task EmployeeCrud_ReturnsServerAssignedIdAndPersistsChanges()
    {
        await using var factory = CreateFactory();
        using HttpClient client = factory.CreateClient();
        var employee = new EmployeeDto
        {
            Name = "Shared React test", Age = 30, State = "TX", Country = "USA",
            Department = EmployeeDepartmentEnum.IT, Gender = GenderEnum.Other
        };
        using HttpResponseMessage created = await client.PostAsJsonAsync("/api/employee", employee).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.Created, created.StatusCode);
        EmployeeDto? saved = await created.Content.ReadFromJsonAsync<EmployeeDto>().ConfigureAwait(false);
        Assert.IsNotNull(saved);
        Assert.IsGreaterThan(0, saved.Id);
        Assert.AreEqual($"/api/employee/{saved.Id}", created.Headers.Location?.OriginalString);

        saved.Name = "Updated shared React test";
        using HttpResponseMessage updated = await client.PutAsJsonAsync($"/api/employee/{saved.Id}", saved).ConfigureAwait(false);
        updated.EnsureSuccessStatusCode();
        EmployeeResponse? found = await client.GetFromJsonAsync<EmployeeResponse>($"/api/employee/{saved.Id}").ConfigureAwait(false);
        Assert.AreEqual(saved.Name, found?.Resource?.Name);
        using HttpResponseMessage deleted = await client.DeleteAsync($"/api/employee/{saved.Id}").ConfigureAwait(false);
        deleted.EnsureSuccessStatusCode();
        using HttpResponseMessage missing = await client.GetAsync($"/api/employee/{saved.Id}").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, missing.StatusCode);
    }
}
