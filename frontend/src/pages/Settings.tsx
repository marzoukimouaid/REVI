import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";

const settingsSchema = z.object({
  webhookSecret: z.string().min(16, "Use at least 16 characters."),
  alertEmail: z.string().email("Enter a valid email address.")
});

type SettingsForm = z.infer<typeof settingsSchema>;

export default function Settings() {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting }
  } = useForm<SettingsForm>({
    resolver: zodResolver(settingsSchema),
    defaultValues: {
      webhookSecret: "",
      alertEmail: ""
    }
  });

  const onSubmit = async () => {
    // TODO: hook this up to backend settings endpoint.
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl">Settings</h1>
        <p className="text-sm text-text-muted">Notification preferences and API keys</p>
      </div>
      <Card className="max-w-xl p-4">
        <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
          <div>
            <p className="text-xs text-text-dim">Webhook secret</p>
            <Input placeholder="••••••••••••••" type="password" {...register("webhookSecret")} />
            {errors.webhookSecret && (
              <p className="mt-1 text-xs text-red">{errors.webhookSecret.message}</p>
            )}
          </div>
          <div>
            <p className="text-xs text-text-dim">Alert email</p>
            <Input placeholder="security@company.com" {...register("alertEmail")} />
            {errors.alertEmail && (
              <p className="mt-1 text-xs text-red">{errors.alertEmail.message}</p>
            )}
          </div>
          <Button disabled={isSubmitting}>Save settings</Button>
        </form>
      </Card>
    </div>
  );
}
