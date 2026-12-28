using System.Globalization;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;
using UISampleSpark.Core.Models.Data;
using UISampleSpark.UI.Themes;

namespace UISampleSpark.UI.Tests;

/// <summary>The garden's server-rendered pages. This client runs no scripts, so it also shows that none are needed.</summary>
[TestClass]
[DoNotParallelize]
public sealed class GardenTests
{
    private static WebApplicationFactory<Program>? _factory;

    [ClassInitialize]
    public static void Initialize(TestContext _) => _factory = new WebApplicationFactory<Program>();

    [ClassCleanup]
    public static void Cleanup() => _factory?.Dispose();

    [TestMethod]
    public async Task Employee_CanBeCreatedChangedAndDeleted()
    {
        using HttpClient client = _factory!.CreateClient();

        string created = await PostAsync(client, "/Garden/Employees/Create", Fields("  Garden <Tester>  ")).ConfigureAwait(false);
        StringAssert.Contains(created, "Employee created.");
        StringAssert.Contains(created, "Garden &lt;Tester&gt;</h1>");
        string id = Regex.Match(created, @"Employees/Edit/(\d+)").Groups[1].Value;

        var changes = Fields("Garden Editor");
        changes["Form.Age"] = "41";
        string updated = await PostAsync(client, $"/Garden/Employees/Edit/{id}", changes).ConfigureAwait(false);
        StringAssert.Contains(updated, "Employee updated.");
        StringAssert.Contains(updated, "<strong>41</strong>");

        string deleted = await PostAsync(client, $"/Garden/Employees/Delete/{id}", []).ConfigureAwait(false);
        StringAssert.Contains(deleted, "Employee deleted.");
        using HttpResponseMessage missing = await client.GetAsync($"/Garden/Employees/Details/{id}").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, missing.StatusCode);
        StringAssert.Contains(await missing.Content.ReadAsStringAsync().ConfigureAwait(false), "This employee does not exist.");
    }

    [TestMethod]
    [DataRow("Name", "   ", "Name is required.")]
    [DataRow("Age", "17", "Employees must be at least 18.")]
    [DataRow("Age", "", "Age is required.")]
    [DataRow("State", "", "State is required.")]
    [DataRow("Country", "", "Country is required.")]
    [DataRow("Department", "", "Choose a department.")]
    [DataRow("Department", "999", "Choose a department.")]
    [DataRow("Gender", "9", "The value &#x27;9&#x27; is invalid.")]
    [DataRow("Age", "abc", "The value &#x27;abc&#x27; is not valid for Age.")]
    public async Task InvalidField_ShowsItsErrorAndSavesNothing(string field, string value, string error)
    {
        using HttpClient client = _factory!.CreateClient();
        int before = await CountAsync().ConfigureAwait(false);
        var fields = Fields("Invalid Person");
        fields[$"Form.{field}"] = value;

        string html = await PostAsync(client, "/Garden/Employees/Create", fields).ConfigureAwait(false);

        StringAssert.Contains(html, $"<p id=\"{field}-error\" class=\"spk-error\">{error}</p>");
        Assert.HasCount(1, Regex.Matches(html, "aria-invalid=\"true\""));
        Assert.HasCount(1, Regex.Matches(html, " autofocus"));
        if (field != "Name") StringAssert.Contains(html, "value=\"Invalid Person\"");
        Assert.AreEqual(before, await CountAsync().ConfigureAwait(false));
    }

    [TestMethod]
    public async Task EditingAnEmployeeThatWasDeleted_Returns404AndDoesNotCreateOne()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        var service = scope.ServiceProvider.GetRequiredService<IEmployeeService>();
        EmployeeDto saved = (await service.SaveAsync(new EmployeeDto(0, "Soon Gone", 30, "TX", "USA", EmployeeDepartmentEnum.IT), default).ConfigureAwait(false)).Resource!;
        string token = Token(await client.GetStringAsync($"/Garden/Employees/Edit/{saved.Id}").ConfigureAwait(false));
        await service.DeleteAsync(saved.Id, default).ConfigureAwait(false);
        int before = await CountAsync().ConfigureAwait(false);

        foreach (string page in new[] { "Edit", "Delete" })
        {
            var fields = Fields("Back Again");
            fields["__RequestVerificationToken"] = token;
            using var content = new FormUrlEncodedContent(fields);
            using HttpResponseMessage response = await client.PostAsync($"/Garden/Employees/{page}/{saved.Id}", content).ConfigureAwait(false);
            Assert.AreEqual(HttpStatusCode.NotFound, response.StatusCode, page);
        }

        Assert.AreEqual(before, await CountAsync().ConfigureAwait(false));
    }

    [TestMethod]
    public async Task DepartmentAddedLater_CanBeChosen()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        string name = $"Research {Guid.NewGuid():N}";
        int id = (await scope.ServiceProvider.GetRequiredService<IDepartmentService>().SaveAsync(null, name, "", default).ConfigureAwait(false)).Resource!.Id;
        var fields = Fields("New Department Person");
        fields["Form.Department"] = $"{id}";

        string html = await PostAsync(client, "/Garden/Employees/Create", fields).ConfigureAwait(false);

        StringAssert.Contains(html, $"<span class=\"spk-badge\">{name}</span>");
    }

    [TestMethod]
    public async Task PageNumberOutOfRange_ShowsTheNearestPage()
    {
        using HttpClient client = _factory!.CreateClient();
        int total = await CountAsync().ConfigureAwait(false);
        int last = (total + 9) / 10;

        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?pageNumber=-5").ConfigureAwait(false), $"{total} employees · Page 1 of {last}");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?pageNumber=9999").ConfigureAwait(false), $"{total} employees · Page {last} of {last}");
    }

    [TestMethod]
    public async Task ThemeFromTheAddress_IsRememberedOnGardenAndReactPages()
    {
        using HttpClient client = _factory!.CreateClient();

        StringAssert.Contains(await client.GetStringAsync("/Garden?theme=sketchy").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/react/").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?theme=nope").ConfigureAwait(false), "data-theme=\"sketchy\"");
    }

    [TestMethod]
    public async Task Dashboard_HeadcountsAddUpToEveryEmployee()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        string name = $"Empty {Guid.NewGuid():N}";
        await scope.ServiceProvider.GetRequiredService<IDepartmentService>().SaveAsync(null, name, "", default).ConfigureAwait(false);
        var data = scope.ServiceProvider.GetRequiredService<EmployeeContext>();
        // The department field is required, so only an id without a department leaves an employee unassigned.
        var unassigned = new Employee { Name = "No Department", Age = 30, State = "TX", Country = "USA", ProfilePicture = "default.jpg", DepartmentId = 987654 };
        data.Employees.Add(unassigned);
        await data.SaveChangesAsync().ConfigureAwait(false);
        try
        {
            string html = await client.GetStringAsync("/Garden").ConfigureAwait(false);

            int[] counts = [.. Regex.Matches(html, @"<strong>(\d+)</strong>\s*</div>\s*<svg").Select(match => int.Parse(match.Groups[1].Value, CultureInfo.InvariantCulture))];
            int departments = await data.Departments.CountAsync().ConfigureAwait(false);
            Assert.HasCount(departments + 1, counts);
            Assert.AreEqual(await CountAsync().ConfigureAwait(false), counts.Sum());
            StringAssert.Contains(html, $"<strong>{counts.Sum()}</strong><span>Employees</span>");
            StringAssert.Contains(html, $"<strong>{departments}</strong><span>Departments</span>");
            StringAssert.Contains(html, $">{name}</a>");
            StringAssert.Contains(html, "<span>Unassigned</span>");
            StringAssert.Contains(html, "<rect width=\"100%\"");
        }
        finally
        {
            data.Employees.Remove(unassigned);
            await data.SaveChangesAsync().ConfigureAwait(false);
        }
    }

    [TestMethod]
    public async Task Departments_ShowTheirEmployees()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        DepartmentDto it = await scope.ServiceProvider.GetRequiredService<IEmployeeService>().FindDepartmentByIdAsync(2, default).ConfigureAwait(false);
        Assert.IsNotEmpty(it.Employees);

        StringAssert.Contains(await client.GetStringAsync("/Garden/Departments").ConfigureAwait(false), $"<span class=\"spk-badge\">{it.Employees.Length} employee");
        string html = await client.GetStringAsync("/Garden/Departments/Details/2").ConfigureAwait(false);
        Assert.HasCount(it.Employees.Length, Regex.Matches(html, "class=\"spk-row\""));
        Assert.HasCount(it.Employees.Length, Regex.Matches(html, "<span class=\"spk-badge\">IT</span>"));

        using HttpResponseMessage missing = await client.GetAsync("/Garden/Departments/Details/999999").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, missing.StatusCode);
    }

    [TestMethod]
    public async Task EveryThemeHasAPageWithItsFacts()
    {
        using HttpClient client = _factory!.CreateClient();
        string list = await client.GetStringAsync("/Garden/Themes").ConfigureAwait(false);

        foreach (SpkTheme theme in _factory.Services.GetRequiredService<SpkThemeCatalog>().Themes)
        {
            StringAssert.Contains(list, $"/Garden/Themes/{theme.Id}\"");
            string html = await client.GetStringAsync($"/Garden/Themes/{theme.Id}").ConfigureAwait(false);
            StringAssert.Contains(html, $"<span class=\"spk-badge\">{theme.Framework}</span>");
            StringAssert.Contains(html, $"<p class=\"spk-lead\">{theme.Intent}</p>");
            StringAssert.Contains(html, $"href=\"{theme.SourceUrl}\"");
            int size = (await client.GetByteArrayAsync(theme.Href).ConfigureAwait(false)).Length;
            StringAssert.Contains(html, $"{(size + 512) / 1024} KB before compression");
        }

        using HttpResponseMessage missing = await client.GetAsync("/Garden/Themes/nope").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, missing.StatusCode);
    }

    [TestMethod]
    [DataRow("Create")]
    [DataRow("Edit/1")]
    [DataRow("Delete/1")]
    public async Task PostWithoutAToken_IsRejected(string page)
    {
        using HttpClient client = _factory!.CreateClient();
        using var content = new FormUrlEncodedContent(Fields("No Token"));
        using HttpResponseMessage response = await client.PostAsync($"/Garden/Employees/{page}", content).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, response.StatusCode);
    }

    private static Dictionary<string, string> Fields(string name) => new()
    {
        ["Form.Name"] = name, ["Form.Age"] = "30", ["Form.State"] = "TX", ["Form.Country"] = "USA",
        ["Form.Department"] = "2", ["Form.Gender"] = "Other",
    };

    private static string Token(string html)
    {
        MatchCollection tokens = Regex.Matches(html, "name=\"__RequestVerificationToken\" type=\"hidden\" value=\"([^\"]+)\"");
        Assert.HasCount(1, tokens);
        return tokens[0].Groups[1].Value;
    }

    private static async Task<string> PostAsync(HttpClient client, string address, Dictionary<string, string> fields)
    {
        fields["__RequestVerificationToken"] = Token(await client.GetStringAsync(address).ConfigureAwait(false));
        using var content = new FormUrlEncodedContent(fields);
        using HttpResponseMessage response = await client.PostAsync(address, content).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.OK, response.StatusCode);
        return await response.Content.ReadAsStringAsync().ConfigureAwait(false);
    }

    private static async Task<int> CountAsync()
    {
        using IServiceScope scope = _factory!.Services.CreateScope();
        return await scope.ServiceProvider.GetRequiredService<IEmployeeService>().CountEmployeesAsync(default).ConfigureAwait(false);
    }
}
