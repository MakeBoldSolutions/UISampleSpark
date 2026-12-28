using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>What the garden's employee pages share.</summary>
/// <param name="service">Reads and saves employees.</param>
public abstract class EmployeePageModel(IEmployeeService service) : PageModel
{
    /// <summary>Reads and saves employees.</summary>
    protected IEmployeeService Service { get; } = service;

    /// <summary>The employee this page is about, or null when it does not exist.</summary>
    public EmployeeDto? Employee { get; private set; }

    /// <summary>A message for the next page, such as "Employee created."</summary>
    [TempData]
    public string? Notice { get; set; }

    /// <summary>Loads the employee. If it is missing, the response becomes 404 and the page says so.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    /// <returns>True when the employee exists.</returns>
    protected async Task<bool> LoadAsync(int id, CancellationToken token)
    {
        Employee = (await Service.FindEmployeeByIdAsync(id, token)).Resource;
        if (Employee is not null)
        {
            return true;
        }

        Response.StatusCode = StatusCodes.Status404NotFound;
        return false;
    }
}

/// <summary>What the create and edit pages share.</summary>
/// <param name="service">Reads and saves employees.</param>
public abstract class EmployeeFormPageModel(IEmployeeService service) : EmployeePageModel(service)
{
    /// <summary>The submitted or prefilled form.</summary>
    [BindProperty]
    public EmployeeForm Form { get; set; } = new();

    /// <summary>The departments to choose from, sorted by name.</summary>
    public IReadOnlyList<DepartmentDto> Departments { get; private set; } = [];

    /// <summary>Loads the department list from the service.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    protected async Task LoadDepartmentsAsync(CancellationToken token) =>
        Departments = [.. (await Service.GetDepartmentsAsync(false, token)).OrderBy(item => item.Name, StringComparer.OrdinalIgnoreCase)];

    /// <summary>Checks the form, including that the department still exists.</summary>
    /// <returns>True when the form can be saved.</returns>
    protected bool IsFormValid()
    {
        if (Form.Department is { } id && Departments.All(item => item.Id != id))
        {
            ModelState.AddModelError($"{nameof(Form)}.{nameof(Form.Department)}", "Choose a department.");
        }

        return ModelState.IsValid;
    }
}
